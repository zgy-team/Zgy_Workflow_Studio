# Vertical geometry follow-up (v0.1.4-dev)

The reported window occupied approximately 1095×1254 px after dragging and
could not be made shorter; the lower execution/property controls were cut off.
The visible graph contained output/selection nodes and a module list of 15
atomic commands.

A separate clone reproduced that graph and measured actual scroll content:
one-column gallery body minimum/preferred height 1148 logical px. Ordinary
offscreen Qt5/6 retained a small scroll viewport hint, so the exact user-side
native growth was not reproduced. The height nevertheless closely resembles
a list-content-sized window, and an unconstrained host-adjusted scroll or
layout hint is a risk. Aero Snap/vertical maximize and actual mixed-DPI
interactions remain separate unverified possibilities.

Changes:
- BoundedScrollArea supplies explicit **size hints**, not fixed widget sizes.
  The inner content keeps its full height and scroll bars; external preferred
  height 260/220 and minimum 48 do not depend on card/form count. Explicit
  AdjustIgnored prevents contents-driven viewport enlargement.
- Gallery preferred/minimum hints are bounded; GraphView suggests 480×320
  with small minimum, rather than the huge logical scene rectangle.
- Top-level and graph layout SetNoConstraint prevents automatic layout
  constraints replacing the deliberate window minimum. Existing 700×440
  root minimum and user resizing remain in effect. No moveEvent resize loop,
  forced window size, display capture or interaction with production Maya.

Regression: isolated Qt5 and Qt6; offscreen and hidden native Windows HWND
at simulated uniform Qt scale factors 100%, 125%, 150%. Recreate 1095×1254,
move repeatedly, reduce to 600/500/440, force gallery body 2500 px and form
body 3000 px with AdjustToContents stress, verify native min track height,
run/apply buttons inside the window, both scrollbars reach their end and
movement preserves size. Existing module gallery and graph interactions
remain valid. Actual mixed-DPI native visible title-bar drag and user
window manager state still require user-side verification.

## Integrated window recovery

Normal native moves never resize. Only an actual normal-window resize/show exceeding the current screen work-area height is clamped after a short settle. The explicit Tools → Restore window size resets native window state and centers a usable size on the current screen. Copy window diagnostics provides geometry, minimum hints, DPR, and screen work area only, not scene paths.
