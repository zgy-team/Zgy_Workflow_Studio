"""Private developer viewer subprocess. No console input or DCC credentials."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.runtime.bridge.view_projection import hello,project,ack,user_closed,read_frame,write_frame,ViewerError


def main():
    from playwright.sync_api import sync_playwright
    scope=hello(read_frame(sys.stdin.buffer));sequence=0
    page_root=ROOT/"desktop"/"native"/"host_view_companion"/"frontend"
    html=(page_root/"index.html").read_text(encoding="utf8")
    # Fixed local assets only, inlined so browser mode opens no server and no URL.
    html=html.replace('<link rel="stylesheet" href="view.css">','<style>'+(page_root/"view.css").read_text(encoding="utf8")+'</style>')
    html=html.replace('<script src="view.js" defer></script>','<script>'+(page_root/"view.js").read_text(encoding="utf8")+'</script>')
    # Script appears in head; ensure body exists before it executes.
    inline=html.index("<script>");finish=html.index("</script>",inline)+9
    script=html[inline:finish];html=html[:inline]+html[finish:];html=html.replace("</body>",script+"</body>")
    html=html.replace("script-src 'self'; style-src 'self'","script-src 'unsafe-inline'; style-src 'unsafe-inline'")
    # Internal fixture mode only, explicitly marked disposable checkout.
    fixture=(ROOT/".host-view-companion-test")
    test=fixture.is_file() and fixture.read_text(encoding="ascii")=="isolated-companion" and os.environ.get("STUDIO_COMPANION_TEST_HEADLESS")=="1"
    kwargs={"headless":test,"timeout":40000}
    if test:
        kwargs.update(executable_path=os.environ["STUDIO_BROWSER_EXECUTABLE"],args=["--no-sandbox","--disable-dev-shm-usage"])
    with sync_playwright() as p:
        browser=p.chromium.launch(**kwargs)
        try:
            context=browser.new_context()
            context.route("**/*",lambda route:route.abort())
            page=context.new_page();page.set_content(html)
            retired={"value":False,"user":False,"abnormal":False}
            def navigation(frame):
                if frame==page.main_frame:retired.update(value=True,abnormal=True)
            def page_closed(*_):
                if not retired["abnormal"] and browser.is_connected():retired.update(value=True,user=True)
                else:retired.update(value=True,abnormal=True)
            page.on("framenavigated",navigation)
            page.on("crash",lambda *_:retired.update(value=True,abnormal=True))
            page.on("close",page_closed)
            browser.on("disconnected",lambda *_:retired.update(value=True,abnormal=True))
            if not page.evaluate("()=>typeof window.proveHostView==='function'"):raise ViewerError("Viewer not ready")
            write_frame(sys.stdout.buffer,ack(scope,"ready",sequence))
            # Worker queue lets the browser continuously process UI closure
            # without granting the page a command channel.
            import threading,queue
            inbox=queue.Queue(maxsize=1)
            def read_input():
                try:
                    while True:
                        frame=read_frame(sys.stdin.buffer);inbox.put(("frame",frame))
                        if frame is None:return
                except Exception:inbox.put(("error",None))
            reader=threading.Thread(target=read_input,daemon=True);reader.start()
            while True:
                try:page.wait_for_timeout(50)
                except Exception:
                    if not retired["user"]:raise
                if retired["user"] and not retired["abnormal"] and browser.is_connected():
                    write_frame(sys.stdout.buffer,user_closed(scope));return 4
                if retired["value"] or page.is_closed() or page.url!="about:blank":raise ViewerError("Viewer retired")
                try:kind,frame=inbox.get_nowait()
                except queue.Empty:continue
                if kind!="frame":raise ViewerError("Private input failed")
                if frame is None:break
                view=project(frame,scope,sequence);sequence=frame["sequence"]
                rendered=page.evaluate("v=>{if(location.href!=='about:blank'||typeof window.proveHostView!=='function')return false;return window.proveHostView(v)}",view)
                if not rendered or retired["value"]:raise ViewerError("Viewer retired")
                write_frame(sys.stdout.buffer,ack(scope,"projected",sequence))
            if not page.evaluate("()=>window.proveHostView(null)"):
                raise ViewerError("Viewer clear failed")
            reader.join(timeout=2)
            if reader.is_alive():raise ViewerError("Private reader failed to stop")
            write_frame(sys.stdout.buffer,ack(scope,"closed",sequence))
        finally:
            if browser.is_connected():browser.close()


if __name__=="__main__":
    try:raise SystemExit(main())
    except Exception:raise SystemExit(2) # no exception strings or private frame logging
