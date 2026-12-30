//! Private pipe owner for the bounded lifetime verifier.
//!
//! This transport handles only exact typed verification and negotiated P4 owner control.
//! No webview IPC, file/path request, command, or URL is introduced.
use crate::{read_frame, Ready, Response, Session, LARGE_LIMIT, SMALL_LIMIT};
use crate::owner::{CloseRequest,CloseResult};
use serde_json::Value;
use std::{
    io::{BufRead, BufReader, Read, Write},
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc::{self, Receiver, SyncSender},
        Arc, Mutex,
    },
    panic::{catch_unwind, AssertUnwindSafe},
    thread,
    time::{Duration, Instant},
};

const FRAME_TIMEOUT: Duration = Duration::from_secs(5);
const WRITE_TIMEOUT: Duration = Duration::from_secs(5);
const OWNER_TIMEOUT: Duration = Duration::from_secs(5);

struct OwnerRequest {
    request: CloseRequest,
    response: SyncSender<CloseResult>,
    deadline: Instant,
}

enum ReadEvent {
    Started,
    Frame(Vec<u8>),
    Closed,
    Failed,
    Stop,
    Owner(OwnerRequest),
}
type WriteRequest = (Vec<u8>, SyncSender<bool>);

/// The native owner monitors the transport separately from the web UI.
/// Cancellation wakes an idle receiver immediately and closes the sole writer
/// after any bounded operation; a caller's ChildGuard additionally kills/reaps a wedged child.
pub struct BrokerHandle {
    stop: Arc<AtomicBool>,
    failed: Arc<AtomicBool>,
    wake: SyncSender<ReadEvent>,
    // A reader holds this only across Started/Frame delivery; a new owner
    // request cannot be inserted between them.
    event_order: Arc<Mutex<()>>,
    owner_enabled: bool,
    owner_busy: AtomicBool,
}
impl BrokerHandle {
    pub fn failed(&self) -> bool {
        self.failed.load(Ordering::Acquire)
    }
    /// One explicit owner command at a time. This is a private parent-side
    /// synchronous API for isolated P4 trials, not a WebView-accessible route.
    /// Busy means no frame was sent; uncertainty after enqueue is terminal
    /// and must never authorize a window close or automatic replay.
    pub fn close_control(&self, request:CloseRequest)->Result<CloseResult,&'static str>{
        if !self.owner_enabled||self.failed()||self.stop.load(Ordering::Acquire){
            return Err("native close owner is unavailable");
        }
        if self.owner_busy.compare_exchange(false,true,Ordering::AcqRel,Ordering::Acquire).is_err(){
            return Err("native close owner is busy");
        }
        struct Busy<'a>(&'a AtomicBool);
        impl Drop for Busy<'_>{fn drop(&mut self){self.0.store(false,Ordering::Release);}}
        let _busy=Busy(&self.owner_busy);
        let (response,receive)=mpsc::sync_channel(1);
        let deadline=Instant::now()+OWNER_TIMEOUT;
        {
            let _order=self.event_order.try_lock().map_err(|_|"native close owner is busy")?;
            self.wake.try_send(ReadEvent::Owner(OwnerRequest{request,response,deadline}))
                .map_err(|_|"native close owner is busy or unavailable")?;
        }
        match receive.recv_timeout(deadline.saturating_duration_since(Instant::now())){
            Ok(result)=>Ok(result),
            Err(_)=>{
                self.failed.store(true,Ordering::Release);
                let _=self.wake.try_send(ReadEvent::Stop);
                Err("native close owner result unknown")
            }
        }
    }
    /// Fixture-only convenience. A transient admission collision before
    /// enqueue means no frame was sent, so it alone is retryable. Never
    /// reissue a request after enqueue, unknown result, deadline or failure.
    /// The existing five-second owner timeout is not extended.
    #[cfg(any(test, feature="owner-window-fixture"))]
    pub fn close_control_fixture(
        &self, deadline:Instant, request:CloseRequest,
    )->Result<CloseResult,&'static str>{
        loop {
            // Reserve the full original command budget; if insufficient,
            // fail the isolated trial before allowing another enqueue.
            if deadline.saturating_duration_since(Instant::now())<OWNER_TIMEOUT {
                return Err("native fixture owner deadline exhausted before admission");
            }
            match self.close_control(request.clone()){
                Err("native close owner is busy"|"native close owner is busy or unavailable")
                    if !self.failed()&&!self.stop.load(Ordering::Acquire)=>{
                        thread::sleep(Duration::from_millis(1));
                    }
                result=>{
                    if Instant::now()>=deadline{
                        return Err("native fixture owner result after deadline")
                    }
                    return result;
                }
            }
        }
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
    event_order: Arc<Mutex<()>>,
}
impl PrivatePipes {
    pub fn new<R, W>(input: R, output: W) -> Self
    where
        R: Read + Send + 'static,
        W: Write + Send + 'static,
    {
        let (read_tx, events) = mpsc::sync_channel(1);
        let wake = read_tx.clone();
        let event_order=Arc::new(Mutex::new(()));
        let read_order=Arc::clone(&event_order);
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
                    let _order=match read_order.lock(){
                        Ok(order)=>order,
                        Err(_)=>{let _=read_tx.send(ReadEvent::Failed);return;}
                    };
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
        Self { events, writer, wake, event_order }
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
                Response::Close(_) => return Err("unexpected native owner response during startup"),
            }
        }
    }

    /// A normal cryptographic rejection has already become a false response
    /// inside Session; only protocol/transport errors mark this broker failed.
    pub fn broker(self, mut session: Session) -> BrokerHandle {
        let stop = Arc::new(AtomicBool::new(false));
        let failed = Arc::new(AtomicBool::new(false));
        let wake = self.wake.clone();
        let owner_enabled=session.owner_enabled();
        let event_order=Arc::clone(&self.event_order);
        let worker_stop = Arc::clone(&stop);
        let worker_failed = Arc::clone(&failed);
        thread::spawn(move || {
            let outcome = (|| -> Result<(), &'static str> {
                let mut waiting:Option<OwnerRequest>=None;
                loop {
                    if worker_stop.load(Ordering::Acquire) {
                        return Ok(());
                    }
                    if worker_failed.load(Ordering::Acquire){
                        return Err("native owner result already unknown");
                    }
                    // Never periodically wake idle P3/P4. A live P4 owner
                    // command has one absolute deadline, including verifier
                    // interleaving; verification cannot extend this deadline.
                    let remaining=waiting.as_ref().map(|r|r.deadline.saturating_duration_since(Instant::now()));
                    let event=if let Some(timeout)=remaining{
                        if timeout.is_zero(){return Err("native close result timed out")}
                        self.events.recv_timeout(timeout).map_err(|_|"native close result timed out")
                    }else{
                        self.events.recv().map_err(|_|"native broker pipe closed")
                    }?;
                    if worker_stop.load(Ordering::Acquire) {return Ok(())}
                    if worker_failed.load(Ordering::Acquire){return Err("native owner result unknown")}
                    match event {
                        ReadEvent::Owner(request)=>{
                            if waiting.is_some(){return Err("multiple native owner requests")}
                            let frame=session.owner_frame(&request.request)?;
                            let time=request.deadline.saturating_duration_since(Instant::now()).min(WRITE_TIMEOUT);
                            if time.is_zero(){return Err("native owner request timed out")}
                            self.send(&frame,time)?;
                            waiting=Some(request);
                        }
                        ReadEvent::Started => {
                            let time=waiting.as_ref().map_or(FRAME_TIMEOUT,|r|
                                r.deadline.saturating_duration_since(Instant::now()).min(FRAME_TIMEOUT));
                            if time.is_zero(){return Err("native close result timed out")}
                            let frame = self.frame_after_start(time)?;
                            if worker_stop.load(Ordering::Acquire) {return Ok(())}
                            if worker_failed.load(Ordering::Acquire){return Err("native owner result unknown")}
                            match session.consume(&frame)? {
                                Response::Verification(reply)=>{
                                    let time=waiting.as_ref().map_or(WRITE_TIMEOUT,|r|
                                        r.deadline.saturating_duration_since(Instant::now()).min(WRITE_TIMEOUT));
                                    if time.is_zero(){return Err("native close result timed out")}
                                    self.send(&reply,time)?;
                                }
                                Response::Ready(_) => return Err("duplicate native readiness"),
                                Response::Close(result)=>{
                                    let request=waiting.take().ok_or("unsolicited native owner result")?;
                                    if Instant::now()>=request.deadline||!request.request.matches(&result){
                                        return Err("native owner result identity differs");
                                    }
                                    request.response.try_send(result).map_err(|_|"native owner receiver unavailable")?;
                                }
                            }
                        }
                        _ => return Err("native broker pipe closed or invalid"),
                    }
                }
            })();
            if outcome.is_err() && !worker_stop.load(Ordering::Acquire) {
                worker_failed.store(true, Ordering::Release);
            }
            // Drop endpoint ownership. No close result ever destroys a
            // window; the owner must separately validate durable DOM/gate state.
        });
        BrokerHandle { stop, failed, wake, event_order, owner_enabled, owner_busy:AtomicBool::new(false) }
    }
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fixture_retries_only_unsent_busy_within_original_deadline() {
        // Deterministically hold the reader's admission lock as though its
        // last Frame had been consumed but the reader had not yet yielded.
        let (wake,events)=mpsc::sync_channel(1);
        let order=Arc::new(Mutex::new(()));
        let handle=BrokerHandle{stop:Arc::new(AtomicBool::new(false)),
            failed:Arc::new(AtomicBool::new(false)),wake,event_order:order.clone(),
            owner_enabled:true,owner_busy:AtomicBool::new(false)};
        let request=CloseRequest::arm("b".repeat(32)).unwrap();
        let held=order.lock().unwrap();
        assert_eq!(handle.close_control(request.clone()).unwrap_err(),"native close owner is busy");
        assert!(matches!(events.try_recv(),Err(mpsc::TryRecvError::Empty)));
        assert_eq!(handle.close_control_fixture(Instant::now()+Duration::from_millis(20),request.clone())
            .unwrap_err(),"native fixture owner deadline exhausted before admission");
        assert!(matches!(events.try_recv(),Err(mpsc::TryRecvError::Empty)));
        thread::scope(|scope|{
            let call=scope.spawn(||handle.close_control_fixture(Instant::now()+Duration::from_secs(10),request.clone()));
            // Lock remains held: neither the initial attempt nor subsequent
            // busy admission checks can send an Owner frame.
            assert!(matches!(events.recv_timeout(Duration::from_millis(25)),Err(mpsc::RecvTimeoutError::Timeout)));
            drop(held);
            let ReadEvent::Owner(sent)=events.recv_timeout(Duration::from_secs(2)).unwrap() else{panic!("expected the first actual owner frame")};
            assert!(sent.request.matches(&serde_json::from_value(serde_json::json!({
                "protocol":1,"nonce":"a".repeat(32),"action":"arm","closeId":"b".repeat(32),"status":"armed"
            })).unwrap()));
            // An enqueued but unconfirmed result is unknown, never retryable.
            drop(sent);
            assert_eq!(call.join().unwrap().unwrap_err(),"native close owner result unknown");
        });
        assert!(handle.failed());
        assert!(matches!(events.try_recv(),Ok(ReadEvent::Stop)));
        assert!(matches!(events.try_recv(),Err(mpsc::TryRecvError::Empty)));
    }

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
