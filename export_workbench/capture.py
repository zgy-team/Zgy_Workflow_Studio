"""Portable explicit-camera preview contract; never captures a desktop."""
from pathlib import Path
import hashlib,json,os,shutil,zipfile
from .runner import Adapter,Capabilities,OptionSpec
from .model import ValidationError
from .png_verify import decode_png

FORMAT="camera-preview"
OPTIONS=(
    OptionSpec("capture_camera","string","相机","精确相机名或唯一有效 active camera；后台不采集桌面。",(FORMAT,),(FORMAT,)),
    OptionSpec("capture_width","integer","宽度","像素宽度",(FORMAT,),(),320,64,1920),
    OptionSpec("capture_height","integer","高度","像素高度",(FORMAT,),(),180,64,1080),
    OptionSpec("capture_fps","integer","播放帧率","指定回放FPS，不修改源场景时基",(FORMAT,),(),24,1,120),
)
MAX_FRAMES=500
RESERVE=64*1024*1024

def file_sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for data in iter(lambda:f.read(1024*1024),b""):h.update(data)
    return h.hexdigest()

def settings(job):
    o=job.options
    if set(o)-{p.key for p in OPTIONS}:raise ValidationError("Unknown camera preview option")
    camera=o.get("capture_camera","")
    if not isinstance(camera,str) or not camera.strip() or camera!=camera.strip() or any(x in camera for x in ("\x00","\n","\r")):raise ValidationError("Exact camera name required")
    values=[]
    for p in OPTIONS[1:]:
        value=o.get(p.key,p.default)
        if type(value) is not int or not p.minimum<=value<=p.maximum:raise ValidationError("Invalid camera preview dimension/FPS")
        values.append(value)
    if job.frames is None or not 1<=job.frames[1]-job.frames[0]+1<=MAX_FRAMES:raise ValidationError("Explicit camera preview frame range of 1–500 frames required")
    return (camera,*values)

def frame_budget(width,height):return width*height*4+height+1024*1024

def required_bytes(width,height,count):
    # PNG worst-case estimate plus stored ZIP coexisting on target volume.
    return frame_budget(width,height)*count*2+RESERVE

def check_space(directory,amount):
    if shutil.disk_usage(str(directory)).free<amount:raise OSError("Insufficient output disk space for staged preview")

class CaptureAdapter(Adapter):
    def __init__(self,host,extensions):
        self.capabilities=Capabilities(host,extensions,(FORMAT,),"Explicit camera preview / background renderer, not interactive viewport capture",options=OPTIONS)

    def validate(self,job):
        super().validate(job)
        if job.formats!=(FORMAT,) or job.targets:raise ValidationError("Camera preview is a separate format and does not take geometry targets")
        camera,w,h,fps=settings(job)
        check_space(job.output_dir,required_bytes(w,h,job.frames[1]-job.frames[0]+1))

    def files(self,job):return [job.name+"_preview.zip"]

    def export(self,job,stage):
        camera,width,height,fps=settings(job)
        start,end=job.frames;count=end-start+1
        source_hash=file_sha(job.source)
        directory=stage/"frames";directory.mkdir()
        if job.host=="maya":
            from .adapters.capture_maya import render_frames
        elif job.host=="blender":
            from .adapters.capture_blender import render_frames
        else:raise ValidationError("Unsupported camera preview host")
        renderer=render_frames(job,stage,camera,width,height)
        frames=[]
        try:
            for ordinal,frame in enumerate(range(start,end+1),1):
                check_space(stage,frame_budget(width,height)*(count-ordinal+1+count)+RESERVE)
                name="frame_%06d.png"%ordinal;path=directory/name
                renderer(frame,path)
                if path.is_symlink() or not path.is_file():raise RuntimeError("Preview renderer did not produce exact frame")
                pixel_sha,png_sha=decode_png(path,width,height)
                frames.append(dict(ordinal=ordinal,frame=frame,file="frames/"+name,pixel_sha256=pixel_sha,png_sha256=png_sha))
                print("[PREVIEW] frame %d/%d (scene %d) verified"%(ordinal,count,frame),flush=True)
        finally:
            close=getattr(renderer,"close",None)
            if close:close()
        if file_sha(job.source)!=source_hash:raise RuntimeError("Source scene changed during preview")
        metadata=dict(schema=1,host=job.host,camera=camera,width=width,height=height,fps=fps,start=start,end=end,frames=frames,
                      source_sha256=source_hash,mode="maya-ogs" if job.host=="maya" else "blender-workbench",
                      fps_policy="playback-rate-only",source_fps=renderer.source_fps,camera_identity=renderer.camera_identity)
        check_space(stage,sum((stage/row["file"]).stat().st_size for row in frames)+RESERVE)
        target=stage/self.files(job)[0]
        with zipfile.ZipFile(target,"x",zipfile.ZIP_STORED,allowZip64=True) as z:
            for row in frames:z.write(stage/row["file"],row["file"])
            z.writestr("manifest.json",json.dumps(metadata,ensure_ascii=False,allow_nan=False,indent=2))
        with zipfile.ZipFile(target) as z:
            if z.testzip() is not None or z.namelist()!=[row["file"] for row in frames]+["manifest.json"]:raise RuntimeError("Preview archive verification failed")
