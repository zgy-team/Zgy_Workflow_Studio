import hashlib,struct,tempfile,unittest,zlib
from fractions import Fraction
from pathlib import Path
from workflow_studio.runtime.capture_video import SIGNATURE,sanitize_png,frame_rate,resolve_tools,encode_frames
from workflow_studio.runtime.model import ValidationError

def chunk(kind,data):
    return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
def png(width=16,height=16,exif=True):
    header=chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))
    pixels=chunk(b"IDAT",zlib.compress((b"\x00"+b"\x50\x70\x90"*width)*height))
    ext=chunk(b"eXIf",b"invalid TIFF") if exif else b""
    return SIGNATURE+header+ext+pixels+ext+chunk(b"IEND",b"")

class CaptureVideoTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
    def file(self,raw):
        p=self.root/"frame.png";p.write_bytes(raw);return p
    def test_rate(self):
        self.assertEqual(frame_rate("30000/1001"),Fraction(30000,1001))
        self.assertEqual(frame_rate(23.976),Fraction(2997,125))
        self.assertEqual(frame_rate(29.97002997002997),Fraction(30000,1001))
        for value in (True,0,-1,241,"invalid","1/0",float("nan"),"9"*100):
            with self.subTest(value=value),self.assertRaises(ValidationError):frame_rate(value)
    def test_sanitize_keeps_image_and_source(self):
        raw=png();path=self.file(raw);before=hashlib.sha256(raw).hexdigest()
        self.assertEqual(sanitize_png(path,16,16),png(exif=False))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)
    def test_bad_crc_and_trailing(self):
        raw=bytearray(png());raw[45]^=1
        with self.assertRaises(ValidationError):sanitize_png(self.file(raw),16,16)
        with self.assertRaises(ValidationError):sanitize_png(self.file(png()+b"tail"),16,16)
        with self.assertRaises(ValidationError):sanitize_png(self.file(png()[:-12]),16,16)
    def test_dimension_and_output_gate(self):
        path=self.file(png())
        with self.assertRaises(ValidationError):sanitize_png(path,32,16)
        with self.assertRaises(ValidationError):encode_frames([path],self.root/"bad.mp4",17,16,30)
        out=self.root/"existing.mp4";out.write_bytes(b"preserve")
        with self.assertRaises(ValidationError):encode_frames([path],out,16,16,30)
        self.assertEqual(out.read_bytes(),b"preserve")
        with self.assertRaises(ValidationError):encode_frames([path,path],self.root/"dup.mp4",16,16,30)
    def test_tool_paths_fail_closed(self):
        with self.assertRaises(ValidationError):resolve_tools("ffmpeg.exe")
        invalid=self.root/"anything.exe";invalid.write_bytes(b"not a tool")
        with self.assertRaises(ValidationError):resolve_tools(invalid)
if __name__=="__main__":unittest.main()
