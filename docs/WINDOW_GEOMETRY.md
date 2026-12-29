# Window geometry regression analysis

User report: moving the Studio window may make it unexpectedly large.
Investigated from v0.1.2-dev main d86adf7 in a separate Windows checkout; no
production Maya window, scene, preferences or screen controls were used.

## Confirmed defects

- StudioWindow.move(delta) and BatchQueueWindow.move(delta) were application
  row reorder handlers that shadowed QWidget.move(x, y / QPoint). Calling
  the native Python Qt overload raised TypeError on both Qt5 and Qt6.
  Renamed to move_step and move_group.
- Long unbroken status text could raise the graph minimum size hint from
  approximately 650 to 1444 px and top-level minimum hint from 740 to 1462 px
  in an offscreen synthetic probe. Such layout pressure is undesirable during
  native geometry/DPI changes. CompactStatusLabel uses an ignored horizontal
  size policy and a bounded single-line hint; its full plain text remains
  available in the tooltip and accessibility description.
- QStackedWidget normally aggregates minimum size hints for hidden pages.
  In Studio, activating sequence and assigning a 2500 px minimum width to
  its hidden graph produced a 2518 px top-level hint on both Qt bindings.
  ActivePageStack calculates the hint only from the active page, preserving
  explicit active-page minimum sizes and refreshing geometry on page change.

## Limits of reproduction

The exact reported native title-bar drag followed by window growth was not
reproduced. Both connected monitors reported 96 DPI / DPR 1. Tests therefore
do not prove a real mixed-DPI monitor transition. They verify repeated
QWidget overload moves and hidden native Win32 SetWindowPos calls without
activating or displaying test windows, under simulated uniform Qt scale
factors 1, 1.25 and 1.5. Long text and hidden page pressure are explicitly
tested. Programmatic resizing remains allowed. No fixed window size or
forced resize on move is introduced; a real interactive Maya title-bar
drag/monitor transition remains a user-side acceptance check.

Tests: `mayapy tests/window_geometry_smoke.py` (offscreen), or
`mayapy tests/window_geometry_smoke.py --native` on Windows with
QT_QPA_PLATFORM=windows. The latter explicitly checks IsWindowVisible=0.
