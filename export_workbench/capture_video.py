"""Strict optional H.264 preview encoding from a verified PNG frame sequence.

FFmpeg consumes a bounded one-frame-at-a-time pipe; the raw original PNGs
remain intact. The caller owns a private export staging directory and publishes
only after exact frame/rate/size verification. No network, shell or audio.
"""
import json
import math
import os
import shutil
import struct
import subprocess
import threading
import tempfile
import zlib
from fractions import Fraction
from pathlib import Path
from .model import ValidationError

SIGNATURE=b"\x89PNG\r\n\x1a\n"
MAX_PNG=128*1024*1024
MAX_FRAMES=100000

def frame_rate(value):
    if isinstance(value,bool) or not isinstance(value,(int,float,str,Fraction)) or len(str(value))>64:
        raise ValidationError("Invalid preview frame rate")
    try:
        rate=Fraction(str(value))
        bounded=rate.limit_denominator(1000000)
    except (ValueError,ZeroDivisionError,OverflowError) as exc:
        raise ValidationError("Invalid preview frame rate") from exc
    if not 1<=bounded<=240 or abs(rate-bounded)>Fraction(1,100000000):
        raise ValidationError("Unsupported preview frame rate")
    return bounded

def resolve_tools(program=None):
    if program:
        path=Path(program)
        if not path.is_absolute():raise ValidationError("FFmpeg must be an absolute executable path")
    else:
        candidate=shutil.which("ffmpeg")
        if not candidate:raise ValidationError("MP4 requires local FFmpeg and ffprobe")
        path=Path(candidate)
    if path.name.lower() not in ("ffmpeg","ffmpeg.exe") or not path.is_file():
        raise ValidationError("Choose a trusted local ffmpeg executable")
    probe=path.with_name("ffprobe.exe" if path.suffix.lower()==".exe" else "ffprobe")
    if not probe.is_file() or not probe.is_absolute():
        raise ValidationError("ffprobe must be installed alongside FFmpeg")
    return path,probe

def sanitize_png(path,width,height):
    """Verify framing/CRC/dimensions and remove only ancillary eXIf metadata.

    Maya OGS produces malformed duplicate eXIf blocks on actual Windows builds;
    FFmpeg's strict PNG decoder otherwise rejects the valid pixels. The original
    is untouched. IDAT data and color-management chunks are preserved, and
    FFmpeg then strictly decodes the complete pixel stream.
    """
    path=Path(path)
    if path.is_symlink() or not path.is_file() or not 33<=path.stat().st_size<=MAX_PNG:
        raise ValidationError("Invalid preview PNG file")
    with path.open("rb") as stream:raw=stream.read(MAX_PNG+1)
    if len(raw)>MAX_PNG or raw[:8]!=SIGNATURE:raise ValidationError("Invalid PNG signature")
    out=bytearray(SIGNATURE);pos=8;first=True;ended=False;idat=False
    while pos<len(raw):
        if len(raw)-pos<12:raise ValidationError("Truncated PNG")
        n,kind=struct.unpack_from(">I4s",raw,pos)
        end=pos+12+n
        if end>len(raw) or not all(65<=x<=90 or 97<=x<=122 for x in kind):
            raise ValidationError("Invalid PNG chunk")
        data=raw[pos+8:pos+8+n]
        crc=struct.unpack_from(">I",raw,pos+8+n)[0]
        if (zlib.crc32(kind+data)&0xffffffff)!=crc:raise ValidationError("PNG CRC mismatch")
        if first:
            if kind!=b"IHDR" or n!=13:raise ValidationError("Missing PNG header")
            w,h,depth=struct.unpack_from(">IIB",data)
            if (w,h)!=(width,height) or depth!=8:raise ValidationError("Unexpected PNG resolution or bit depth")
            first=False
        elif kind==b"IHDR":raise ValidationError("Duplicate PNG header")
        if kind==b"IDAT":idat=True
        if kind==b"IEND":
            if n!=0 or end!=len(raw):raise ValidationError("Invalid PNG end marker")
            ended=True
        if kind!=b"eXIf":out.extend(raw[pos:end])
        pos=end
    if not ended or not idat:raise ValidationError("Incomplete PNG image")
    return bytes(out)

class _WindowsJob:
    """Prevent an optional FFmpeg worker from surviving a killed DCC parent."""
    def __init__(self):
        self.handle=None
        if os.name!="nt":return
        import ctypes as ct
        from ctypes import wintypes as wt
        class Basic(ct.Structure):
            _fields_=[("PerProcessUserTimeLimit",ct.c_longlong),("PerJobUserTimeLimit",ct.c_longlong),
                      ("LimitFlags",wt.DWORD),("MinimumWorkingSetSize",ct.c_size_t),
                      ("MaximumWorkingSetSize",ct.c_size_t),("ActiveProcessLimit",wt.DWORD),
                      ("Affinity",ct.c_size_t),("PriorityClass",wt.DWORD),("SchedulingClass",wt.DWORD)]
        class IO(ct.Structure):
            _fields_=[(key,ct.c_ulonglong) for key in ("ReadOperationCount","WriteOperationCount","OtherOperationCount",
                                                     "ReadTransferCount","WriteTransferCount","OtherTransferCount")]
        class Extended(ct.Structure):
            _fields_=[("BasicLimitInformation",Basic),("IoInfo",IO),("ProcessMemoryLimit",ct.c_size_t),
                      ("JobMemoryLimit",ct.c_size_t),("PeakProcessMemoryUsed",ct.c_size_t),("PeakJobMemoryUsed",ct.c_size_t)]
        kernel=ct.WinDLL("kernel32",use_last_error=True)
        kernel.CreateJobObjectW.argtypes=[ct.c_void_p,wt.LPCWSTR];kernel.CreateJobObjectW.restype=wt.HANDLE
        kernel.SetInformationJobObject.argtypes=[wt.HANDLE,ct.c_int,ct.c_void_p,wt.DWORD];kernel.SetInformationJobObject.restype=wt.BOOL
        kernel.AssignProcessToJobObject.argtypes=[wt.HANDLE,wt.HANDLE];kernel.AssignProcessToJobObject.restype=wt.BOOL
        kernel.CloseHandle.argtypes=[wt.HANDLE];kernel.CloseHandle.restype=wt.BOOL
        self.kernel=kernel;self.handle=kernel.CreateJobObjectW(None,None)
        if not self.handle:raise OSError(ct.get_last_error(),"Cannot create encoder job")
        info=Extended();info.BasicLimitInformation.LimitFlags=0x2000
        if not kernel.SetInformationJobObject(self.handle,9,ct.byref(info),ct.sizeof(info)):
            code=ct.get_last_error();self.close();raise OSError(code,"Cannot guard encoder lifetime")
    def assign(self,process):
        if self.handle is not None:
            import ctypes as ct
            if not self.kernel.AssignProcessToJobObject(self.handle,int(process._handle)):
                raise OSError(ct.get_last_error(),"Cannot guard encoder process")
    def close(self):
        if self.handle is not None:self.kernel.CloseHandle(self.handle);self.handle=None

def verify_video(path,probe,width,height,rate,count):
    command=[str(probe),"-v","error","-count_frames","-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,nb_read_frames,nb_frames,pix_fmt,duration:format=format_name",
             "-of","json",str(path)]
    try:
        guard=_WindowsJob();process=None
        try:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                     shell=False,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            guard.assign(process)
            stdout,stderr=process.communicate(timeout=max(30,min(1800,count*2)))
            if process.returncode!=0:raise ValueError(stderr.decode("utf-8",errors="replace")[-4000:])
        except BaseException:
            if process is not None and process.poll() is None:process.kill();process.wait()
            raise
        finally:guard.close()
        value=json.loads(stdout.decode("utf-8"));streams=value["streams"]
        if not isinstance(streams,list) or len(streams)!=1:raise ValueError("Unexpected streams")
        video=streams[0]
        if (video["codec_type"]!="video" or video["codec_name"]!="h264" or video["pix_fmt"]!="yuv420p"
            or (video["width"],video["height"])!=(width,height) or int(video["nb_read_frames"])!=count
            or Fraction(video["avg_frame_rate"])!=rate or "mp4" not in value["format"]["format_name"].split(",")):
            raise ValueError("Video differs from plan: expected %dx%d, %s FPS, %d frames, found %sx%s, %s FPS, %s frames"%(width,height,rate,count,video.get("width"),video.get("height"),video.get("avg_frame_rate"),video.get("nb_read_frames")))
        if "nb_frames" in video and video["nb_frames"]!="N/A" and int(video["nb_frames"])!=count:raise ValueError("Frame count mismatch")
        if "duration" in video and video["duration"]!="N/A":
            if abs(Fraction(video["duration"])-Fraction(count,1)/rate)>Fraction(1,1000):raise ValueError("Duration mismatch")
        return dict(codec="h264",pixel_format="yuv420p",width=width,height=height,fps=str(rate),frames=count)
    except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError,ZeroDivisionError) as exc:
        raise ValidationError("MP4 verification failed: "+str(exc)) from exc

def encode_frames(frames,destination,width,height,fps,ffmpeg=None):
    """Stream verified frame PNGs in declared ordinal order to a staged MP4."""
    frames=[Path(p) for p in frames];target=Path(destination)
    if not frames or len(frames)>MAX_FRAMES or len(set(frames))!=len(frames):raise ValidationError("Invalid preview frame sequence")
    if type(width)is not int or type(height)is not int or not 16<=width<=8192 or not 16<=height<=8192 or width%2 or height%2:
        raise ValidationError("H.264 preview requires even width and height")
    if not target.is_absolute() or not target.parent.is_dir() or target.suffix.lower()!=".mp4" or os.path.lexists(target):
        raise ValidationError("A new absolute staged .mp4 path is required")
    rate=frame_rate(fps);exe,probe=resolve_tools(ffmpeg)
    command=[str(exe),"-nostdin","-n","-hide_banner","-loglevel","error","-err_detect","explode",
             "-f","image2pipe","-framerate",str(rate),"-vcodec","png","-i","pipe:0",
             "-frames:v",str(len(frames)),"-an","-map_metadata","-1","-c:v","libx264","-preset","medium",
             "-crf","20","-pix_fmt","yuv420p","-movflags","+faststart",str(target)]
    guard=_WindowsJob();process=None;failure=[]
    with tempfile.TemporaryFile() as err:
        try:
            process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=err,shell=False,
                               creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            guard.assign(process)
            def feed():
                try:
                    for path in frames:process.stdin.write(sanitize_png(path,width,height))
                except (OSError,ValueError,RuntimeError) as exc:failure.append(exc)
                finally:
                    try:process.stdin.close()
                    except OSError:pass
            writer=threading.Thread(target=feed,daemon=True);writer.start()
            code=process.wait(timeout=max(60,min(3600,len(frames)*3)))
            writer.join(timeout=5)
            if writer.is_alive() or failure or code!=0:
                err.seek(0,os.SEEK_END);n=err.tell();err.seek(max(0,n-4096))
                detail=err.read().decode("utf-8",errors="replace")
                raise ValidationError("MP4 encoding failed: "+(str(failure[0]) if failure else detail or str(code)))
        except BaseException:
            if process is not None and process.poll() is None:process.kill();process.wait()
            # The parent stage owns all partial files, never publishes them.
            raise
        finally:guard.close()
    return verify_video(target,probe,width,height,rate,len(frames))
