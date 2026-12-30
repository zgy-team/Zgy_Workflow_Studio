"""Local source/build freshness and explicit offline launcher behavior."""
import io,json,shutil,tempfile,unittest,struct,platform,os,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from tools import host_view_companion_launcher as launcher
from tools import launch_host_view_companion as console_launcher


class LocalLauncherTests(unittest.TestCase):
    def fixture(self,folder):
        root=Path(folder)
        for rel in launcher.INPUTS:
            dest=root/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(launcher.ROOT/rel,dest)
        exe=root/launcher.EXE_REL;exe.parent.mkdir(parents=True,exist_ok=True)
        # Deliberately synthetic structure, never executed.
        pe=bytearray(90);pe[:2]=b"MZ";struct.pack_into("<I",pe,60,64);pe[64:68]=b"PE\0\0"
        machine={"amd64":0x8664,"x86_64":0x8664,"arm64":0xaa64,"aarch64":0xaa64,"x86":0x14c,"i386":0x14c,"i686":0x14c}.get(platform.machine().lower(),0x8664)
        struct.pack_into("<HH",pe,68,machine,1);struct.pack_into("<HHH",pe,84,2,2,0x10b if machine==0x14c else 0x20b)
        exe.write_bytes(pe)
        return root,exe

    def test_missing_tampered_and_stale_build_never_validate(self):
        with tempfile.TemporaryDirectory() as td:
            root,exe=self.fixture(td)
            with self.assertRaises(launcher.LaunchError):launcher.validate_build(root)
            original=exe.read_bytes();source=launcher.source_sha(root)
            built=launcher.stamp_build(root,source)
            self.assertEqual(launcher.validate_build(root),built)
            exe.write_bytes(b"MZ changed")
            with self.assertRaises(launcher.LaunchError):launcher.validate_build(root)
            exe.write_bytes(original)
            src=root/"desktop/native/host_view_companion/frontend/view.js"
            src.write_bytes(src.read_bytes()+b"\n// developer source changed")
            with self.assertRaises(launcher.LaunchError):launcher.validate_build(root)
            with self.assertRaises(launcher.LaunchError):launcher.stamp_build(root,source)

    def test_explicit_build_is_locked_offline_and_requires_exact_artifact(self):
        with tempfile.TemporaryDirectory() as td:
            root,exe=self.fixture(td)
            class Child:
                def __init__(self,name):
                    self.stdout=io.StringIO(json.dumps(dict(reason="compiler-artifact",
                        target=dict(name=launcher.NAME,kind=["example"]),executable=str(name)))+"\n")
                def wait(self):return 0
                def poll(self):return 0
            with patch.object(launcher,"installed_cargo",return_value=["installed-cargo"]),patch.object(
                launcher.subprocess,"Popen",return_value=Child(exe)) as spawn:
                launcher.build(root)
            args=spawn.call_args.args[0]
            for flag in ("--locked","--offline","--example",launcher.NAME):self.assertIn(flag,args)
            self.assertEqual(spawn.call_args.kwargs["env"]["CARGO_NET_OFFLINE"],"true")
            self.assertEqual(launcher.validate_build(root)["example"],launcher.NAME)
            with patch.object(launcher,"installed_cargo",return_value=["installed-cargo"]),patch.object(
                launcher.subprocess,"Popen",return_value=Child(exe.parent/"wrong.exe")):
                with self.assertRaises(launcher.LaunchError):launcher.build(root)

    def test_human_streams_with_strict_windows_codepage(self):
        # Actual print-equivalent output streams, not a mock of the status writer.
        # CP1252 is common for redirected Windows Python; UTF-8 keeps Chinese.
        for encoding in ("cp1252","utf-8"):
            with self.subTest(encoding=encoding),tempfile.TemporaryDirectory() as td:
                root,exe=self.fixture(td)
                out_bytes,err_bytes=io.BytesIO(),io.BytesIO()
                out=io.TextIOWrapper(out_bytes,encoding=encoding,errors="strict")
                err=io.TextIOWrapper(err_bytes,encoding=encoding,errors="strict")
                class Child:
                    def __init__(self):
                        self.stdout=io.StringIO(json.dumps({"reason":"compiler-message",
                            "message":{"rendered":"warning: 编译诊断\n"}})+"\n"+
                            json.dumps(dict(reason="compiler-artifact",
                            target=dict(name=launcher.NAME,kind=["example"]),executable=str(exe)))+"\n")
                    def wait(self):return 0
                    def poll(self):return 0
                with patch.object(sys,"stdout",out),patch.object(sys,"stderr",err),patch.object(
                    launcher,"ROOT",root),patch.object(launcher.os,"name","nt"),patch.object(
                    launcher,"validate_build",return_value={"version":launcher.__version__}):
                    self.assertEqual(launcher.main([]),0)
                    with self.assertRaises(SystemExit) as help_exit:console_launcher.main(["--help"])
                    self.assertEqual(help_exit.exception.code,0)
                    # Actual console entry must reject redirected stdin, not throw on reporting.
                    with patch.object(sys,"stdin",io.StringIO("")),patch.object(console_launcher,"HostViewConsole") as viewer:
                        self.assertEqual(launcher.main(["run"]),2)
                        viewer.assert_not_called()
                with patch.object(sys,"stdout",out),patch.object(sys,"stderr",err),patch.object(
                    launcher,"installed_cargo",return_value=["installed-cargo"]),patch.object(
                    launcher.subprocess,"Popen",return_value=Child()):
                    launcher.build(root)
                with patch.object(sys,"stdout",out),patch.object(sys,"stderr",err),patch.object(
                    launcher.os,"name","nt"),patch.object(launcher,"validate_build",
                    side_effect=launcher.LaunchError("独立查看器构建记录无效。","Companion build record is invalid.")):
                    self.assertEqual(launcher.main([]),2)
                out.flush();err.flush()
                stdout=out_bytes.getvalue().decode(encoding);stderr=err_bytes.getvalue().decode(encoding)
                self.assertIn("Independent Playwright browser viewer",stdout)
                if encoding=="cp1252":
                    self.assertIn("Companion build check passed: "+launcher.__version__,stdout)
                    self.assertIn("Explicit offline companion build",stdout)
                    self.assertIn("Start this companion in a real interactive terminal.",stderr)
                    self.assertIn("Companion build record is invalid.",stderr)
                    self.assertIn(r"warning: \u7f16\u8bd1\u8bca\u65ad",stderr)
                else:
                    self.assertIn("独立宿主查看器构建检查通过",stdout)
                    self.assertIn("显式离线构建独立查看器",stdout)
                    self.assertIn("请使用真实交互终端启动。",stderr)
                    self.assertIn("独立查看器构建记录无效。",stderr)
                    self.assertIn("warning: 编译诊断",stderr)

    @unittest.skipUnless(os.name=="nt","Windows file lock")
    def test_windows_companion_lock_prevents_other_process_and_releases(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            child=("import sys;from pathlib import Path;sys.path.insert(0,%r);"
                   "from tools.host_view_companion_launcher import companion_lock,LaunchError;\n"
                   "try:\n with companion_lock(Path(sys.argv[1]),create=True): pass\n"
                   "except LaunchError:raise SystemExit(7)") % str(launcher.ROOT)
            command=[sys.executable,"-B","-c",child,td]
            with launcher.companion_lock(root,create=True):
                self.assertEqual(subprocess.run(command,timeout=8).returncode,7)
            self.assertEqual(subprocess.run(command,timeout=8).returncode,0)

    def test_default_is_check_only_and_run_never_builds(self):
        with patch.object(launcher.os,"name","nt"),patch.object(launcher,"validate_build",return_value={"version":launcher.__version__}) as check,patch.object(launcher,"build") as build:
            with patch.object(console_launcher,"main",return_value=0) as run:
                self.assertEqual(launcher.main([]),0);run.assert_not_called()
                self.assertEqual(launcher.main(["run"]),0);run.assert_called_once_with([])
                self.assertEqual(check.call_count,2);build.assert_not_called()
