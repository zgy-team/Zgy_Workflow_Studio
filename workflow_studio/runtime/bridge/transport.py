"""Bounded framed JSON over a fixed loopback connection."""
import socket,struct,time
from .protocol import MAX_FRAME,canonical,decode,BridgeError

LOOPBACK="127.0.0.1"
def _remaining(deadline):
    left=deadline-time.monotonic()
    if left<=0:raise TimeoutError("Bridge request timed out")
    return left

def receive(sock,deadline):
    def read(size):
        data=bytearray()
        while len(data)<size:
            sock.settimeout(_remaining(deadline))
            chunk=sock.recv(size-len(data))
            if not chunk:raise ConnectionError("Local bridge disconnected")
            data.extend(chunk)
        return bytes(data)
    size=struct.unpack("!I",read(4))[0]
    if not 0<size<=MAX_FRAME:raise BridgeError("bad_request","Bridge message size limit")
    return decode(read(size))

def send(sock,value,deadline):
    raw=canonical(value);sock.settimeout(_remaining(deadline));sock.sendall(struct.pack("!I",len(raw))+raw)

def listener():
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        sock.bind((LOOPBACK,0));sock.listen(4);sock.settimeout(.2)
        return sock
    except BaseException:sock.close();raise
