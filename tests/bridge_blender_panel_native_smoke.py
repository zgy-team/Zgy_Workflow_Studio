
"""Native Blender add-on panel lifecycle on real Blender without GUI control."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import bpy
import workflow_studio_blender as addon
from workflow_studio_blender import bridge_panel
from workflow_studio.runtime.adapters.blender import bridge
addon.register()
try:
    assert hasattr(bpy.types,"ZGWS_PT_bridge")
    bpy.context.window_manager.zgws_root=str(ROOT)
    # Background validation must not silently allow a production connector.
    try:assert bpy.ops.zgws.bridge_start()=={"CANCELLED"}
    except RuntimeError as exc:assert "interactive Blender" in str(exc)
    assert bridge.connection() is None
    # Register a synthetic read-only endpoint through the tested adapter seam.
    bridge_panel._ADAPTER=bridge;server=bridge.start(manual_pump=True)
    assert server.running
finally:addon.unregister()
assert not server.running and not hasattr(bpy.types,"ZGWS_PT_bridge")
assert bridge.connection() is None
print("BLENDER BRIDGE PANEL: native registration/unregister cleanup, explicit start boundary PASS",flush=True)
