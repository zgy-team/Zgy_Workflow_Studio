"""Trusted cancellable console input for the opt-in host viewer.

No line-reading background thread and no echoed pairing fallback. The viewer
may retire while the user is idle at *any* prompt.
"""
import os,sys,time,threading

class TerminalCancelled(EOFError):
    """The owner/viewer closed while waiting at a terminal prompt."""


def _require_tty(stdin,stderr):
    if not stdin.isatty() or not stderr.isatty():
        raise RuntimeError("请使用真实交互终端。")


def _cancelled(stop):
    if stop is not None and stop.is_set():
        raise TerminalCancelled("查看器已关闭。")


def _windows_read(prompt,*,secret,stop,stdin,stderr):
    # Read actual UTF-16 key events from the current trusted console handle.
    # Unlike getwch's ambiguous extended-key prefix, this preserves "à" and
    # exact Unicode DCC names. No line-mode or echo fallback.
    import ctypes,msvcrt
    from ctypes import wintypes as wt
    class KeyEvent(ctypes.Structure):
        _fields_=[("down",wt.BOOL),("repeat",wt.WORD),("virtual_key",wt.WORD),
                  ("scan",wt.WORD),("char",wt.WCHAR),("control_state",wt.DWORD)]
    class Event(ctypes.Union):
        _fields_=[("key",KeyEvent),("padding",ctypes.c_byte*16)]
    class InputRecord(ctypes.Structure):
        _fields_=[("event_type",wt.WORD),("event",Event)]
    if ctypes.sizeof(InputRecord)!=20:raise RuntimeError("Unexpected Win32 console input ABI")
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.GetConsoleMode.argtypes=[wt.HANDLE,ctypes.POINTER(wt.DWORD)];k.GetConsoleMode.restype=wt.BOOL
    k.SetConsoleMode.argtypes=[wt.HANDLE,wt.DWORD];k.SetConsoleMode.restype=wt.BOOL
    k.WaitForSingleObject.argtypes=[wt.HANDLE,wt.DWORD];k.WaitForSingleObject.restype=wt.DWORD
    k.ReadConsoleInputW.argtypes=[wt.HANDLE,ctypes.POINTER(InputRecord),wt.DWORD,ctypes.POINTER(wt.DWORD)];k.ReadConsoleInputW.restype=wt.BOOL
    k.FlushConsoleInputBuffer.argtypes=[wt.HANDLE];k.FlushConsoleInputBuffer.restype=wt.BOOL
    handle=wt.HANDLE(msvcrt.get_osfhandle(stdin.fileno()));original=wt.DWORD()
    if not k.GetConsoleMode(handle,ctypes.byref(original)):raise RuntimeError("Not a Win32 console")
    chars=[]
    try:
        if not k.SetConsoleMode(handle,original.value&~(0x2|0x4)):raise RuntimeError("Cannot disable console echo")
        if secret and not k.FlushConsoleInputBuffer(handle):raise RuntimeError("Cannot clear console typeahead")
        stderr.write(prompt);stderr.flush()
        while True:
            _cancelled(stop)
            wait=k.WaitForSingleObject(handle,50)
            if wait==258:continue
            if wait!=0:raise RuntimeError("Console wait failed")
            _cancelled(stop)
            record=InputRecord();count=wt.DWORD()
            if not k.ReadConsoleInputW(handle,ctypes.byref(record),1,ctypes.byref(count)) or count.value!=1:
                raise RuntimeError("Console read failed")
            if record.event_type!=1:continue
            key=record.event.key
            if not key.down:continue
            ch=key.char
            if ch in ("\r","\n"):
                # Normalize valid UTF-16 pairs without echoing any secrets.
                return "".join(chars).encode("utf-16-le","surrogatepass").decode("utf-16-le")
            if ch=="\x03":raise KeyboardInterrupt
            if ch=="\x1a":raise EOFError
            if ch=="\x1b":
                chars.clear()
                if not secret:stderr.write("\r"+prompt+" "*64+"\r"+prompt);stderr.flush()
                continue
            for _ in range(min(key.repeat,4096)):
                if ch=="\b":
                    if chars:
                        removed=chars.pop()
                        if 0xDC00<=ord(removed)<=0xDFFF and chars and 0xD800<=ord(chars[-1])<=0xDBFF:chars.pop()
                        if not secret:stderr.write("\b \b");stderr.flush()
                    continue
                if not ch or ord(ch)<32 or len(chars)>=4096:continue
                if not secret:
                    if 0xD800<=ord(ch)<=0xDBFF:pass
                    elif 0xDC00<=ord(ch)<=0xDFFF:
                        if chars and 0xD800<=ord(chars[-1])<=0xDBFF:
                            stderr.write((chars[-1]+ch).encode("utf-16-le","surrogatepass").decode("utf-16-le"));stderr.flush()
                    else:stderr.write(ch);stderr.flush()
                chars.append(ch)
    except (TerminalCancelled,EOFError,KeyboardInterrupt):
        if not k.FlushConsoleInputBuffer(handle):raise RuntimeError("Cannot clear cancelled input") from None
        raise
    finally:
        # Even if input flushing fails or gets interrupted, always attempt
        # to restore the original terminal flags. A failed flush/restore is
        # an error, never a purportedly safe successful secret input.
        try:
            if secret and not k.FlushConsoleInputBuffer(handle):raise RuntimeError("Cannot clear private input")
        finally:
            if not k.SetConsoleMode(handle,original.value):raise RuntimeError("Cannot restore console mode")
            stderr.write("\n");stderr.flush()


def _posix_read(prompt,*,secret,stop,stdin,stderr):
    import select,termios
    fd=stdin.fileno();original=termios.tcgetattr(fd)
    # Canonical line discipline buffers a line until Enter/EOF; select never
    # waits on unfinished input. Refuse an unfamiliar terminal mode.
    if not original[3]&termios.ICANON:raise RuntimeError("终端输入模式不安全，已取消。")
    modified=list(original)
    if secret:modified[3]&=~(termios.ECHO|getattr(termios,"ECHONL",0))
    try:
        # Flush unfinished prior input so a previous prompt cannot become a
        # hidden pairing code. Restore the exact original flags afterwards.
        if secret:termios.tcsetattr(fd,termios.TCSAFLUSH,modified)
        stderr.write(prompt);stderr.flush()
        while True:
            _cancelled(stop)
            if not select.select([fd],[],[],.05)[0]:continue
            _cancelled(stop)
            # os.read on a canonical TTY reads one completed line, avoiding
            # Python's text-reader buffering from blocking a different prompt.
            raw=os.read(fd,4097)
            if not raw:raise EOFError
            if len(raw)>4096:raise RuntimeError("输入过长，已取消。")
            return raw.decode(stdin.encoding or "utf-8").rstrip("\r\n")
    except TerminalCancelled:
        termios.tcflush(fd,termios.TCIFLUSH)
        raise
    finally:
        if secret:
            termios.tcsetattr(fd,termios.TCSAFLUSH,original)
            stderr.write("\n");stderr.flush()


def read_terminal(prompt,*,secret=False,stop=None,stdin=None,stderr=None):
    stdin=sys.stdin if stdin is None else stdin;stderr=sys.stderr if stderr is None else stderr
    _require_tty(stdin,stderr);_cancelled(stop)
    try:
        if os.name=="nt":return _windows_read(prompt,secret=secret,stop=stop,stdin=stdin,stderr=stderr)
        return _posix_read(prompt,secret=secret,stop=stop,stdin=stdin,stderr=stderr)
    except (TerminalCancelled,EOFError,KeyboardInterrupt):raise
    except Exception:raise RuntimeError("终端无法保证私有可取消输入，已取消。") from None
