"""Actual Blender → isolated trusted Python owner → static Chromium view.

No Studio HTTP server, production Tauri IPC or renderer-held credentials.
Private test driver emulates the owner-selected view boundary.
"""
from concurrent.futures import ThreadPoolExecutor
import json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.runtime.bridge.protocol import new_id
from bridge_native_smoke import wait_for


class OwnerProcess:
    def __init__(self):
        self.nonce=new_id();self.window=new_id()
        self.proc=subprocess.Popen([sys.executable,"-I","-S","-B",str(ROOT/"tests/bridge_owner_fixture.py")],
                                   stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                   cwd=str(ROOT))
        self.pool=ThreadPoolExecutor(1)
        try:
            self.send(dict(kind="host-view-fixture",nonce=self.nonce,window=self.window))
            if self.recv()!=dict(kind="host-view-fixture-ready",nonce=self.nonce,window=self.window):
                raise AssertionError("Unexpected owner handshake")
        except BaseException:
            self.proc.terminate();self.proc.wait(timeout=10);self.pool.shutdown(wait=True)
            raise
    def send(self,value):
        self.proc.stdin.write(json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii")+b"\n")
        self.proc.stdin.flush()
    def recv(self):
        line=self.pool.submit(self.proc.stdout.readline).result(timeout=10)
        assert line,"Private owner terminated"
        return json.loads(line)
    def call(self,op,body=None,**override):
        ident=new_id()
        frame=dict(nonce=self.nonce,window=self.window,id=ident,op=op,body=body if body is not None else {})
        frame.update(override);self.send(frame)
        response=self.recv()
        if response["nonce"]!=self.nonce or response["window"]!=self.window or response["id"]!=frame["id"]:
            raise AssertionError("Private owner response scope mismatch")
        assert set(response)=={"nonce","window","id","ok","view","receipt","error"}
        return response
    def close(self):
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:self.proc.terminate();self.proc.wait(timeout=10)
        self.pool.shutdown(wait=True)
        assert self.proc.returncode==0


def main():
    from playwright.sync_api import sync_playwright
    blender=os.environ.get("ZGY_TEST_BLENDER");chromium=os.environ.get("STUDIO_BROWSER_EXECUTABLE")
    if not blender or not chromium:raise SystemExit("Set ZGY_TEST_BLENDER and STUDIO_BROWSER_EXECUTABLE")
    with tempfile.TemporaryDirectory(prefix="studio_host_owner_") as td:
        root=Path(td);log=root/"blender.log"
        with log.open("wb") as output:
            host=subprocess.Popen([blender,"-b","--factory-startup","--disable-autoexec","--python-exit-code","17",
                "--python",str(ROOT/"tests/bridge_native_host_fixture.py"),"--","blender",td,"targets"],
                cwd=td,env=dict(os.environ,BLENDER_USER_CONFIG=str(root/"blender_config")),stdout=output,stderr=subprocess.STDOUT)
            owners=[]
            try:
                wait_for(root/"ready",host)
                # Pairing is read by the private owner-controlled test driver,
                # never sent to browser state, args, URL or environment.
                code=(root/"ready").read_text(encoding="ascii");(root/"ready").unlink()
                a=OwnerProcess();owners.append(a)
                b=OwnerProcess();owners.append(b)
                with sync_playwright() as p:
                    browser=p.chromium.launch(executable_path=chromium,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"],timeout=30000)
                    context=browser.new_context()
                    requests=[];context.on("request",lambda req:requests.append(req.url))
                    page=context.new_page();page.set_content((ROOT/"tests/bridge_owner_web_view.html").read_text(encoding="utf8"))
                    forbidden=[code,code.split("-",2)[-1],a.nonce,a.window,b.nonce,b.window,"BridgeBody","HiddenMesh",td]
                    def show(reply,expected,ok=True):
                        # Owner projects ONLY this field (never raw private envelope).
                        if reply["ok"]!=ok:raise AssertionError("Unexpected projected view outcome")
                        assert bool(page.evaluate("v=>window.projectHostView(v)",reply["view"]))==ok
                        rendered=page.locator("#view").inner_text()
                        if any(x not in rendered for x in expected):raise AssertionError("Expected rendered owner data missing")
                        if reply["receipt"]:forbidden.append(reply["receipt"])
                        if any(v in page.content() for v in forbidden):raise AssertionError("Private material leaked to renderer DOM")
                        if page.url!="about:blank":raise AssertionError("Fixture navigated")
                    show(a.call("pair",dict(pairing_code=code,host="blender")),["Blender","已配对"])
                    s=a.call("read");r=s["receipt"];show(s,["播放范围：101 – 105","当前帧：102.5","选择对象：1"])
                    show(a.call("report",dict(receipt=r)),["网格：4","相机：1","骨架：0"])
                    checks=[dict(name="BridgeBody",format="obj-snapshot"),dict(name="Camera",format="obj-snapshot"),
                            dict(name="HiddenMesh",format="fbx")]
                    show(a.call("check",dict(receipt=r,checks=checks)),["目标 1 · OBJ：当前资格通过","目标 2 · OBJ：不是网格","目标 3 · FBX：不可见"])
                    show(a.call("report",dict(receipt=r),window=b.window),[],ok=False)
                    # Same real endpoint with second explicit pairing supersedes first.
                    show(b.call("pair",dict(pairing_code=code,host="blender")),["已配对"])
                    show(a.call("report",dict(receipt=r)),[],ok=False)
                    s=b.call("read");r2=s["receipt"];show(s,["当前帧：102.5"])
                    (root/"change").touch();wait_for(root/"changed",host)
                    changed=b.call("report",dict(receipt=r2));assert changed["error"]=="scene_changed";show(changed,[],ok=False)
                    s=b.call("read");show(s,["播放范围：111 – 115","当前帧：112.5"])
                    show(b.call("disconnect"),["已断开"])
                    show(b.call("report",dict(receipt=s["receipt"])),[],ok=False)
                    # Malformed envelope must not render. This is a synthetic
                    # marker, not any real private receipt or pairing material.
                    assert not page.evaluate("v=>window.projectHostView(v)",dict(kind="snapshot",token="fixture-never-render-this"))
                    assert "fixture-never-render-this" not in page.content()
                    # Page has no transport and no persistence. All owner data
                    # was pushed by this trusted driver, not requested by JS.
                    assert not requests
                    context.close();browser.close()
                (root/"stop").touch();assert host.wait(timeout=40)==0
            finally:
                for owner in owners:owner.close()
                (root/"stop").touch()
                if host.poll() is None:
                    try:host.wait(timeout=10)
                    except subprocess.TimeoutExpired:host.terminate();host.wait(timeout=10)
        assert "main-thread fixture unchanged: blender" in log.read_text(errors="replace")
    print("Actual Blender owner-pipe → Chromium output-only view PASS: real snapshot/report/targets, window/session/scene rejection, no browser secret/network, fixture unchanged")


if __name__=="__main__":main()
