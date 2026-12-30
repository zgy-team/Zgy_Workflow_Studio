//! Private pipe owner for the bounded lifetime verifier.
//!
//! This transport handles only the Session's exact typed verification protocol.
//! No webview IPC, file/path request, command, or URL is introduced.
use crate::{read_frame, Ready, Response, Session, LARGE_LIMIT, SMALL_LIMIT};
use serde_json::Value;
use std::{
    io::{BufRead, BufReader, Read, Write},
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc::{self, Receiver, SyncSender},
        Arc,
    },
    panic::{catch_unwind, AssertUnwindSafe},
    thread,
    time::{Duration, Instant},
};

const FRAME_TIMEOUT: Duration = Duration::from_secs(5);
const WRITE_TIMEOUT: Duration = Duration::from_secs(5);

enum ReadEvent {
    Started,
    Frame(Vec<u8>),
    Closed,
    Failed,
    Stop,
}
type WriteRequest = (Vec<u8>, SyncSender<bool>);

/// The native owner monitors the transport separately from the web UI.
/// Cancellation wakes an idle receiver immediately and closes the sole writer
/// after any bounded operation; a caller's ChildGuard additionally kills/reaps a wedged child.
pub struct BrokerHandle {
    stop: Arc<AtomicBool>,
    failed: Arc<AtomicBool>,
    wake: SyncSender<ReadEvent>,
}
impl BrokerHandle {
    pub fn failed(&self) -> bool {
        self.failed.load(Ordering::Acquire)
    }
    pub fn stop(&self) {
        self.stop.store(true, Ordering::Release);
        // A full queue already contains an event that wakes the receiver.
        // Never block shutdown behind a reader or an in-progress frame.
        let _ = self.wake.try_send(ReadEvent::Stop);
    }
}
impl Drop for BrokerHandle {
    fn drop(&mut self) {
        self.stop();
    }
}

/// Reader and writer workers each own exactly one pipe endpoint.
/// The queues are bounded; no frame or command is accepted from public IPC.
pub struct PrivatePipes {
    events: Receiver<ReadEvent>,
    writer: SyncSender<WriteRequest>,
    wake: SyncSender<ReadEvent>,
}
impl PrivatePipes {
    pub fn new<R, W>(input: R, output: W) -> Self
    where
        R: Read + Send + 'static,
        W: Write + Send + 'static,
    {
        let (read_tx, events) = mpsc::sync_channel(1);
        let wake = read_tx.clone();
        thread::spawn(move || {
            // The stop handle also retains a sender. A panicking reader must
            // explicitly notify the receiver, rather than relying on disconnect.
            let outcome = catch_unwind(AssertUnwindSafe(|| {
                let mut reader = BufReader::new(input);
                loop {
                    // Idle is legitimate. Announce the first buffered byte so a
                    // partial line cannot hold the broker indefinitely.
                    match reader.fill_buf() {
                        Ok(bytes) if !bytes.is_empty() => {}
                        Ok(_) => {
                            let _ = read_tx.send(ReadEvent::Closed);
                            return;
                        }
                        Err(_) => {
                            let _ = read_tx.send(ReadEvent::Failed);
                            return;
                        }
                    }
                    if read_tx.send(ReadEvent::Started).is_err() {
                        return;
                    }
                    match read_frame(&mut reader) {
                        Ok(line) if !line.is_empty() && line.len() <= LARGE_LIMIT => {
                            let complete = line.ends_with(b"\n");
                            if read_tx.send(ReadEvent::Frame(line)).is_err() || !complete {
                                return;
                            }
                        }
                        _ => {
                            let _ = read_tx.send(ReadEvent::Failed);
                            return;
                        }
                    }
                }
            }));
            if outcome.is_err() {
                let _ = read_tx.send(ReadEvent::Failed);
            }
        });
        let (writer, writes) = mpsc::sync_channel::<WriteRequest>(1);
        thread::spawn(move || {
            let mut output = output;
            while let Ok((line, ack)) = writes.recv() {
                let ok = output.write_all(&line).and_then(|_| output.flush()).is_ok();
                let _ = ack.send(ok);
                if !ok {
                    return;
                }
            }
            // EOF is the sole graceful-shutdown signal to the Python child.
        });
        Self { events, writer, wake }
    }

    fn send(&self, value: &Value, timeout: Duration) -> Result<(), &'static str> {
        let mut line = serde_json::to_vec(value).map_err(|_| "invalid broker reply")?;
        line.push(b'\n');
        if line.len() > SMALL_LIMIT {
            return Err("native reply too large");
        }
        let (reply, ack) = mpsc::sync_channel(1);
        // There is at most one write awaiting acknowledgement. A full/disconnected
        // queue is an invariant failure rather than an unbounded block.
        self.writer
            .try_send((line, reply))
            .map_err(|_| "native pipe writer unavailable")?;
        match ack.recv_timeout(timeout) {
            Ok(true) => Ok(()),
            _ => Err("native pipe write failed or timed out"),
        }
    }

    fn frame_after_start(&self, timeout: Duration) -> Result<Vec<u8>, &'static str> {
        match self.events.recv_timeout(timeout) {
            Ok(ReadEvent::Frame(line)) => Ok(line),
            _ => Err("native pipe frame failed or timed out"),
        }
    }

    /// Retain the existing single bounded startup handshake. No post-ready
    /// broker starts before a valid Session readiness response.
    pub fn startup(&self, session: &mut Session, timeout: Duration) -> Result<Ready, &'static str> {
        let deadline = Instant::now() + timeout;
        let remaining = || deadline.saturating_duration_since(Instant::now());
        self.send(&session.hello(), remaining().min(WRITE_TIMEOUT))?;
        loop {
            if remaining().is_zero() {
                return Err("native startup timed out");
            }
            match self.events.recv_timeout(remaining()) {
                Ok(ReadEvent::Started) => {}
                _ => return Err("native startup read failed or timed out"),
            }
            let frame = self.frame_after_start(remaining().min(FRAME_TIMEOUT))?;
            match session.consume(&frame)? {
                Response::Verification(reply) => self.send(&reply, remaining().min(WRITE_TIMEOUT))?,
                Response::Ready(ready) => return Ok(ready),
            }
        }
    }

    /// A normal cryptographic rejection has already become a false response
    /// inside Session; only protocol/transport errors mark this broker failed.
    pub fn broker(self, mut session: Session) -> BrokerHandle {
        let stop = Arc::new(AtomicBool::new(false));
        let failed = Arc::new(AtomicBool::new(false));
        let wake = self.wake.clone();
        let worker_stop = Arc::clone(&stop);
        let worker_failed = Arc::clone(&failed);
        thread::spawn(move || {
            let outcome = (|| -> Result<(), &'static str> {
                loop {
                    if worker_stop.load(Ordering::Acquire) {
                        return Ok(());
                    }
                    let event = self.events.recv();
                    if worker_stop.load(Ordering::Acquire) {
                        return Ok(());
                    }
                    match event {
                        Ok(ReadEvent::Started) => {
                            let frame = self.frame_after_start(FRAME_TIMEOUT)?;
                            if worker_stop.load(Ordering::Acquire) {
                                return Ok(());
                            }
                            match session.consume(&frame)? {
                                Response::Verification(reply) => self.send(&reply, WRITE_TIMEOUT)?,
                                Response::Ready(_) => return Err("duplicate native readiness"),
                            }
                        }
                        _ => return Err("native broker pipe closed or invalid"),
                    }
                }
            })();
            if outcome.is_err() && !worker_stop.load(Ordering::Acquire) {
                worker_failed.store(true, Ordering::Release);
            }
            // Drop this transport and its sole write sender. A stuck write
            // is bounded by the caller's process supervisor and ChildGuard.
        });
        BrokerHandle { stop, failed, wake }
    }
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stop_wakes_idle_child_pipe_without_marking_failure() {
        use std::process::{Command, Stdio};
        let python = std::env::var_os("STUDIO_BROKER_FIXTURE_PYTHON").unwrap_or_else(|| "python".into());
        let mut child = Command::new(python)
            .args(["-I", "-S", "-B", "-c", "import sys; sys.stdin.buffer.read(); sys.exit(0)"])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .expect("isolated Python child");
        let pipes = PrivatePipes::new(child.stdout.take().unwrap(), child.stdin.take().unwrap());
        let session = Session::new_broker("a".repeat(32), "0.1.59-dev".into()).unwrap();
        let handle = pipes.broker(session);
        thread::sleep(Duration::from_millis(150));
        assert!(!handle.failed());
        assert!(child.try_wait().unwrap().is_none());
        handle.stop();
        let until = Instant::now() + Duration::from_secs(3);
        while Instant::now() < until && child.try_wait().unwrap().is_none() {
            thread::sleep(Duration::from_millis(10));
        }
        let exit = child.try_wait().unwrap();
        if exit.is_none() {
            let _ = child.kill();
            let _ = child.wait();
        }
        assert!(exit.expect("stop must close the idle child's stdin").success());
        assert!(!handle.failed());
    }

    #[test]
    fn reader_panic_is_terminal_even_with_wake_sender() {
        struct PanicReader;
        impl Read for PanicReader {
            fn read(&mut self, _buf: &mut [u8]) -> std::io::Result<usize> {
                panic!("injected reader failure")
            }
        }
        let pipes = PrivatePipes::new(PanicReader, std::io::sink());
        let session = Session::new_broker("a".repeat(32), "0.1.59-dev".into()).unwrap();
        let handle = pipes.broker(session);
        let until = Instant::now() + Duration::from_secs(3);
        while Instant::now() < until && !handle.failed() {
            thread::sleep(Duration::from_millis(10));
        }
        assert!(handle.failed());
    }
}
