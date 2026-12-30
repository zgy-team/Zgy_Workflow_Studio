"""Native Tk controls against actual loopback and optional actual Blender.

Windows CI runs the real widgets/owned window event. Linux can run the same
Blender fixture via --controller-only when an authorized display is absent.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.host_view_native_panel import HostViewPanel, PanelWorker, render_view
from test_host_view_native_panel_authoring import SyntheticPanelHost, wait_until, result_of
from bridge_native_smoke import wait_for


def close_owned_window(root, panel):
    if os.name != "nt":
        # The registered real Tk WM handler, not a fake widget.
        root.tk.call(root.protocol("WM_DELETE_WINDOW"))
        return
    import ctypes
    from ctypes import wintypes as wt
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetAncestor.argtypes = [wt.HWND, wt.UINT]
    user.GetAncestor.restype = wt.HWND
    user.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user.GetWindowThreadProcessId.restype = wt.DWORD
    user.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user.GetWindowTextW.restype = ctypes.c_int
    user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user.PostMessageW.restype = wt.BOOL
    hwnd = user.GetAncestor(root.winfo_id(), 2)  # GA_ROOT of this owned Tk widget.
    pid = wt.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    title = ctypes.create_unicode_buffer(256)
    user.GetWindowTextW(hwnd, title, len(title))
    assert hwnd and pid.value == os.getpid() and title.value == root.title(), "Owned Tk window identity mismatch"
    assert user.PostMessageW(hwnd, 0x10, 0, 0), "Unable to post owned WM_CLOSE"
    wait_until(lambda: panel.closing, tick=root.update, timeout=2)


def synthetic_tk():
    import tkinter as tk
    host = SyntheticPanelHost()
    root = tk.Tk()
    panel = HostViewPanel(root)
    try:
        root.update()
        assert root.winfo_viewable(), "Real Tk window did not map"
        assert len(root.winfo_children()) > 0
        assert panel.code_entry.cget("show") not in ("", None)
        assert panel.code_entry.cget("exportselection") in (0, "0", False)
        code = host.server.pairing.code()
        forbidden = (code, host.ident, "PrivatePanelScene", "PrivatePanelMesh", "fixture-panel-private.blend")
        def tick():
            root.update()
            host.pump()
        def text():
            return panel.result_text.get("1.0", "end-1c")
        def assert_safe():
            for value in forbidden:
                assert value not in text() and value not in panel.status_var.get(), "Private value in visible widget"
            assert str(panel.result_text.cget("state")) == "disabled"
        def click(action, *, pairing=None):
            if pairing is not None:
                panel.code_entry.insert(0, pairing)
            assert not panel.buttons[action].instate(("disabled",)), "Expected enabled actual action"
            panel.buttons[action].invoke()
            assert panel.busy
            if pairing is not None:
                assert panel.code_entry.get() == "", "Pairing input not immediately cleared"
            assert all(button.instate(("disabled",)) for button in panel.buttons.values())
            assert "102.5" not in text(), "Previous result retained while operation pending"
            wait_until(lambda: not panel.busy, tick=tick)
            assert_safe()
        assert panel.buttons["read"].instate(("disabled",))
        click("pair", pairing=code)
        assert "Blender" in text()
        assert panel.buttons["report"].instate(("disabled",))
        click("read")
        assert "102.5" in text() and "101" in text() and "105" in text()
        click("report")
        assert "网格：4" in text() and "相机：1" in text()
        click("fbx")
        assert "FBX" in text() and "符合资格" in text()
        click("obj")
        assert "OBJ" in text() and "符合资格" in text()
        click("clear")
        assert panel.buttons["report"].instate(("disabled",))
        click("read")
        host.change()
        click("report")
        assert "暂无结果" in text() and "重新读取" in panel.status_var.get()
        click("read")
        assert "112.5" in text()
        click("pair", pairing="")
        assert panel.buttons["read"].instate(("disabled",))
        assert panel.buttons["report"].instate(("disabled",))
        click("pair", pairing=code)
        click("read")
        click("pair", pairing="x" * 129)
        assert panel.buttons["read"].instate(("disabled",))
        assert panel.buttons["report"].instate(("disabled",))
        click("pair", pairing=code)
        click("clear")
        # Model a result delivered after its 30-second deadline using only the
        # worker's injectable local clock (no change to UI/system clock, no
        # reduced timeout). The real Tk event loop is not pumped until the
        # actual loopback read has placed its stale result in the queue.
        real_clock = panel.session.clock
        panel.session.clock = lambda: real_clock() - 31.
        try:
            panel.buttons["read"].invoke()
            assert panel.busy
            wait_until(lambda: not panel.session.results.empty(), tick=host.pump)
            assert "112.5" not in text()
        finally:
            panel.session.clock = real_clock
        wait_until(lambda: not panel.busy, tick=tick)
        assert "读取已过期" in panel.status_var.get()
        assert "暂无结果" in text()
        assert panel.buttons["report"].instate(("disabled",))
        assert panel.buttons["fbx"].instate(("disabled",))
        assert panel.buttons["obj"].instate(("disabled",))
        assert_safe()
        click("read")
        assert "112.5" in text()
        click("disconnect")
        assert panel.buttons["read"].instate(("disabled",))
        click("pair", pairing=code)
        click("read")
        assert "112.5" in text()
        # Actual Tk read click, actual bridge socket pending, actual WM_CLOSE.
        # Keep host main-thread pumping paused until close acceptance.
        panel.buttons["read"].invoke()
        wait_until(host.pending, tick=root.update, timeout=2)
        close_owned_window(root, panel)
        assert panel.closing and panel.worker.is_alive()
        assert all(button.instate(("disabled",)) for button in panel.buttons.values())
        assert "112.5" not in text(), "Closing window exposed old result"
        host.pump()
        # root.update may destroy Tcl application after verified owner close.
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and panel.worker.is_alive():
            try:root.update()
            except tk.TclError:break
            time.sleep(.01)
        panel.worker.join(timeout=1)
        assert panel.session.closed_ok.is_set() and not panel.worker.is_alive()
        assert panel.session.results.empty(), "Late result escaped closed GUI worker"
        # Drive final poll until the actual native window is destroyed.
        def window_gone():
            try:root.update();return not root.winfo_exists()
            except tk.TclError:return True
        wait_until(window_gone, timeout=3)
        del code
    finally:
        panel.session.request_close()
        panel.worker.join(timeout=8)
        host.close()
        try:root.destroy()
        except tk.TclError:pass
    print("HOST_VIEW_NATIVE_PANEL_TK_SYNTHETIC_PASS")


def actual_source_entry():
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes as wt
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user.EnumWindows.argtypes = [callback, wt.LPARAM]
    user.EnumWindows.restype = wt.BOOL
    user.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user.GetWindowThreadProcessId.restype = wt.DWORD
    user.IsWindowVisible.argtypes = [wt.HWND]
    user.IsWindowVisible.restype = wt.BOOL
    user.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user.GetWindowTextW.restype = ctypes.c_int
    user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user.PostMessageW.restype = wt.BOOL
    # Launch the same Python source branch that StartHostViewCompanion.cmd
    # invokes: no PE, no secrets/input, no Tauri process, no browser.
    with tempfile.TemporaryDirectory(prefix="studio_panel_launch_") as folder:
        with (Path(folder) / "launch.log").open("wb") as log:
            proc = subprocess.Popen([sys.executable, "-I", "-B",
                str(ROOT / "tools/host_view_companion_launcher.py"), "panel"],
                cwd=folder, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            try:
                title = "Workflow Studio · 宿主只读控制（开发版）"
                def own_title(hwnd):
                    pid = wt.DWORD()
                    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if proc.poll() is not None or pid.value != proc.pid or not user.IsWindowVisible(hwnd):
                        return False
                    value = ctypes.create_unicode_buffer(256)
                    user.GetWindowTextW(hwnd, value, len(value))
                    return value.value == title
                matches = []
                @callback
                def visit(hwnd, _):
                    if own_title(hwnd):
                        matches.append(hwnd)
                    return True
                def find():
                    matches.clear()
                    user.EnumWindows(visit, 0)
                    return len(matches) == 1
                wait_until(find, timeout=12)
                # Validate the same owned HWND/PID/title immediately before
                # posting its actual operating-system close event.
                assert own_title(matches[0]), "Source launcher window is no longer owned"
                assert user.PostMessageW(matches[0], 0x10, 0, 0)
                assert proc.wait(timeout=10) == 0, "Source launch did not close cleanly"
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)
    print("HOST_VIEW_NATIVE_PANEL_SOURCE_ENTRY_PASS")


def real_blender_controller():
    blender = os.environ.get("ZGY_TEST_BLENDER")
    if not blender:
        raise SystemExit("Set ZGY_TEST_BLENDER to an installed Blender")
    with tempfile.TemporaryDirectory(prefix="studio_native_panel_") as folder:
        fixture = Path(folder)
        with (fixture / "host.log").open("wb") as log:
            proc = subprocess.Popen([blender, "-b", "--factory-startup", "--disable-autoexec",
                "--python-exit-code", "17", "--python", str(ROOT / "tests/bridge_native_host_fixture.py"),
                "--", "blender", folder, "targets"], cwd=folder,
                env=dict(os.environ, BLENDER_USER_CONFIG=str(fixture / "blender_config")),
                stdout=log, stderr=subprocess.STDOUT)
            worker = PanelWorker()
            try:
                wait_for(fixture / "ready", proc)
                code = (fixture / "ready").read_text(encoding="ascii")
                (fixture / "ready").unlink()
                paired = result_of(worker, "pair", host="blender", code=code)
                assert paired.view["host"] == "blender"
                read = result_of(worker, "read")
                assert read.view["frame"] == 102.5 and read.view["playback"] == [101., 105.]
                report = result_of(worker, "report")
                assert report.view["meshes"] == 4 and report.view["cameras"] == 1
                checks = result_of(worker, "obj")
                assert checks.view["checks"] == [dict(index=1, format="obj-snapshot", status="eligible")]
                for result in (paired, read, report, checks):
                    assert code not in repr(result) and code not in render_view(result.view)
                (fixture / "change").touch()
                wait_for(fixture / "changed", proc)
                assert result_of(worker, "report").view is None
                assert result_of(worker, "read").view["frame"] == 112.5
                assert result_of(worker, "disconnect").host == ""
                del code
                worker.request_close()
                worker.thread.join(timeout=8)
                assert worker.closed_ok.is_set() and not worker.thread.is_alive()
                (fixture / "stop").touch()
                assert proc.wait(timeout=30) == 0
            finally:
                worker.request_close()
                worker.thread.join(timeout=8)
                if proc.poll() is None:
                    (fixture / "stop").touch()
                    try:proc.wait(timeout=12)
                    except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
        assert b"main-thread fixture unchanged: blender" in (fixture / "host.log").read_bytes()
    print("HOST_VIEW_NATIVE_PANEL_REAL_BLENDER_CONTROLLER_PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--controller-only", action="store_true")
    args = parser.parse_args()
    if args.synthetic == args.controller_only:
        parser.error("Choose exactly one fixture")
    if args.synthetic:
        synthetic_tk()
        actual_source_entry()
    else:real_blender_controller()
