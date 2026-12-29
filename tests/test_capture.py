import hashlib,json,struct,tempfile,unittest,zlib,zipfile
from pathlib import Path
from unittest.mock import patch
from workflow_studio.runtime.model import Job,ValidationError
from workflow_studio.runtime.runner import plan,run
from workflow_studio.runtime.png_verify import decode_png
from workflow_studio import Registry,Workflow,compile_workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.graph import migrate_workflow
from workflow_studio.graph_composite import compose_graph

def png(w,h,color):
    def chunk(tag,payload):
        return struct.pack(">I",len(payload))+tag+payload+struct.pack(">I",zlib.crc32(tag+payload)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress((b"\0"+bytes(color)*w)*h))+chunk(b"IEND",b"")

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/"scene.blend";self.source.write_bytes(b"synthetic")
        self.raw=dict(schema=1,host="blender",source=str(self.source),output_dir=str(self.root),name="capture",
                      formats=["camera-preview"],targets=[],frames=[-1,1],options=dict(capture_camera="Camera",capture_width=64,capture_height=64,capture_fps=25))
    def test_png_decode_crc_size(self):
        p=self.root/"p.png";p.write_bytes(png(64,64,[1,2,3]))
        pixel,sha=decode_png(p,64,64);self.assertEqual(pixel,hashlib.sha256(bytes([1,2,3])*64*64).hexdigest())
        with self.assertRaises(ValueError):decode_png(p,32,64)
        data=bytearray(p.read_bytes());data[-1]^=1;p.write_bytes(data)
        with self.assertRaises(ValueError):decode_png(p,64,64)
    def test_invalid_capture_drafts(self):
        for change in (dict(frames=None),dict(frames=[1,501]),dict(formats=["camera-preview","abc"]),dict(targets=["Body"]),dict(options={"capture_camera":""}),dict(options={"capture_camera":"Camera","capture_width":10000})):
            with self.subTest(change=change),self.assertRaises((ValidationError,OSError)):plan(Job.parse(dict(self.raw,**change)))
    def test_space_preflight(self):
        from types import SimpleNamespace
        with patch("workflow_studio.runtime.capture.shutil.disk_usage",return_value=SimpleNamespace(free=1)):
            with self.assertRaises(OSError):plan(Job.parse(self.raw))
    def test_archive_and_source_guard(self):
        def fake(job,stage,camera,width,height):
            def renderer(frame,path):path.write_bytes(png(width,height,[frame+2,3,4]))
            renderer.source_fps=30;renderer.camera_identity=camera;return renderer
        with patch("workflow_studio.runtime.adapters.blender.capture.render_frames",fake):
            outputs=run(Job.parse(self.raw))
            with zipfile.ZipFile(outputs[0]) as z:
                m=json.loads(z.read("manifest.json"));self.assertEqual([(r["frame"],r["ordinal"]) for r in m["frames"]],[(-1,1),(0,2),(1,3)])
                self.assertEqual(m["fps"],25);self.assertEqual(m["source_fps"],30);self.assertEqual(len({r["pixel_sha256"] for r in m["frames"]}),3)
            with self.assertRaises(FileExistsError):run(Job.parse(self.raw))
        def bad(job,stage,camera,width,height):
            def renderer(frame,path):path.write_bytes(b"not png")
            renderer.source_fps=30;renderer.camera_identity=camera;return renderer
        with patch("workflow_studio.runtime.adapters.blender.capture.render_frames",bad):
            with self.assertRaises(ValueError):run(Job.parse(dict(self.raw,name="bad")))
        self.assertFalse((self.root/"bad_preview.zip").exists())
        def changed(job,stage,camera,width,height):
            def renderer(frame,path):path.write_bytes(png(width,height,[1,2,3]));job.source.write_bytes(b"changed")
            renderer.source_fps=30;renderer.camera_identity=camera;return renderer
        with patch("workflow_studio.runtime.adapters.blender.capture.render_frames",changed):
            with self.assertRaises(RuntimeError):run(Job.parse(dict(self.raw,name="changed")))
        self.assertFalse((self.root/"changed_preview.zip").exists())
    def test_source_rate_and_video_preflight(self):
        def fake(job,stage,camera,width,height):
            def renderer(frame,path):path.write_bytes(png(width,height,[frame+2,3,4]))
            renderer.source_fps=30000/1001;renderer.camera_identity=camera;return renderer
        opts=dict(self.raw["options"],capture_fps=0)
        with patch("workflow_studio.runtime.adapters.blender.capture.render_frames",fake):
            output=run(Job.parse(dict(self.raw,options=opts,name="source_rate")))
            with zipfile.ZipFile(output[0]) as z:
                m=json.loads(z.read("manifest.json"));self.assertEqual(m["fps"],"30000/1001");self.assertEqual(m["fps_policy"],"scene-rate")
        with self.assertRaises(ValidationError):
            plan(Job.parse(dict(self.raw,options=dict(opts,capture_mp4=True,capture_ffmpeg="relative.exe"))))
        with self.assertRaises(ValidationError):
            plan(Job.parse(dict(self.raw,options=dict(opts,capture_mp4=True,capture_width=65))))
        with patch("workflow_studio.runtime.capture.resolve_tools",return_value=("test","test")),patch("workflow_studio.runtime.adapters.blender.capture.render_frames",fake),patch("workflow_studio.runtime.capture.encode_frames",side_effect=ValidationError("Encoding failed")):
            invalid=Job.parse(dict(self.raw,name="failed_video",options=dict(opts,capture_mp4=True)))
            self.assertEqual(plan(invalid)[1],("failed_video_preview.zip","failed_video_preview.mp4"))
            with self.assertRaises(ValidationError):run(invalid)
        self.assertFalse((self.root/"failed_video_preview.zip").exists())
        self.assertFalse((self.root/"failed_video_preview.mp4").exists())
    def test_graph_composite_camera_private(self):
        reg=Registry()
        def step(kind,**params):
            inst=reg.instance("builtin."+kind+"@1.0.0")
            return reg.normalize(ModuleInstance(inst.id,inst.ref,params)).document()
        wf=Workflow.parse(dict(schema=1,name="Capture",steps=[step("blender.scene.source",host="blender",source=str(self.source)),
            step("context.output",directory=str(self.root),name="capture"),step("blender.context.frames",frames=[-1,1]),
            step("blender.capture.camera-preview",camera="PrivateCamera")],composites=[]))
        graph=migrate_workflow(wf);manifest,combined=compose_graph(graph,{n.id for n in graph.nodes},"Preview")
        self.assertNotIn("PrivateCamera",str(manifest));task=compile_workflow(combined).tasks[0]
        self.assertEqual(task.draft["options"]["capture_camera"],"PrivateCamera")
        self.assertEqual(task.artifacts[0].type,"FileSet")
if __name__=="__main__":unittest.main()
