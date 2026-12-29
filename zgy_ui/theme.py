# -*- coding: utf-8 -*-
"""Semantic colors and scope-local glass styles. No Maya dependency."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent / "resources"
PALETTE = json.loads((ROOT / "daiqing_palette.json").read_text(encoding="utf-8"))["rgb"]
THEME_IDS = ("daiqing-dark", "daiqing-light", "heritage", "liquid-dark", "liquid-light")
# Palette colors are imported verbatim; derived surfaces and semantic warning
# colors keep text legible against glass layers. Never use app-wide QSS.
THEMES = {
    "daiqing-dark": dict(label="黛青山 · 夜", canvas=PALETTE["800"], base=PALETTE["900"],
        glow=PALETTE["600"], surface="#103146", panel="#143C50", input="#092538",
        border="#396078", highlight="#739CB4", text="#EAF7FC", muted="#B4CCDA",
        subtle="#85B3CB", accent=PALETTE["100"], accent_text="#001325", accent_hover=PALETTE["50"],
        selected="#254D60", disabled="#768FA1", good="#A8DCC7", good_bg="#174A46",
        warn="#F1D29B", warn_bg="#52442F", danger="#F7BBC0", danger_bg="#512C3C",
        danger_border="#A85867", glass="rgba(46,90,111,42)", glass_edge="rgba(133,179,203,67)",
        glass_top="rgba(97,142,165,82)", glass_bottom="rgba(19,65,85,108)"),
    "daiqing-light": dict(label="黛青山 · 昼", canvas="#EDF6F9", base="#DDEDF3",
        glow=PALETTE["100"], surface="#F8FCFE", panel="#E8F3F8", input="#FFFFFF",
        border="#A6C3CE", highlight="#6F96AB", text="#112F40", muted="#3C5D6D",
        subtle="#2E5A6F", accent=PALETTE["500"], accent_text="#FFFFFF", accent_hover=PALETTE["600"],
        selected="#D1E6F0", disabled="#7C95A2", good="#175B43", good_bg="#D9EFE4",
        warn="#724719", warn_bg="#F6E8CB", danger="#8D2733", danger_bg="#F8DFE3",
        danger_border="#C36C77", glass="rgba(255,255,255,155)", glass_edge="rgba(97,142,165,88)",
        glass_top="rgba(255,255,255,222)", glass_bottom="rgba(209,235,245,132)"),
    "heritage": dict(label="国风 · 藏青", canvas="#17242E", base="#111C25",
        glow="#2C3E50", surface="#22323F", panel="#2C3E50", input="#192934",
        border="#415361", highlight="#C8A276", text="#F2E8D5", muted="#C5C7BD",
        subtle="#C8A276", accent="#D4AF37", accent_text="#17242E", accent_hover="#E6C86D",
        selected="#38434A", disabled="#8C969E", good="#D2E3BB", good_bg="#4A5F44",
        warn="#E6BD8D", warn_bg="#5B4937", danger="#F5B6BA", danger_bg="#462F36",
        danger_border="#9D2933", glass="rgba(44,62,80,100)", glass_edge="rgba(200,162,118,54)",
        glass_top="rgba(200,162,118,50)", glass_bottom="rgba(44,62,80,98)")
}


# Optical themes are opt-in; legacy material IDs and indices are preserved.
THEMES["liquid-dark"] = dict(THEMES["daiqing-dark"],label="Liquid · 夜",
    canvas="#091526",base="#050A14",glow="#2E5A6F",surface="#203344",panel="#1A2A3A",
    input="#101C2A",border="#436273",highlight="#9FC4D6",text="#F3FAFF",muted="#C5DCE7",
    subtle="#B2D1DF",accent="#D1F3FF",accent_text="#102637",accent_hover="#EDFCFF",
    selected="#3B5868")
THEMES["liquid-light"] = dict(THEMES["daiqing-light"],label="Liquid · 昼",
    canvas="#DAE6EF",base="#EEF5F9",glow="#AAD9F2",surface="#F2F7FB",panel="#DFEBF3",
    input="#FAFCFF",border="#A9C0D0",highlight="#7199B0",text="#102E40",muted="#315568",
    subtle="#2E5A6F",accent="#2E5A6F",accent_text="#FFFFFF",accent_hover="#134155",selected="#CADDEB")

# Derived UI material colors. Primary / status colors retain accessible contrast.
for _id,_tokens in THEMES.items():
    light=_id in ("daiqing-light","liquid-light")
    _tokens.update(
        field_bg="rgba(255,255,255,105)" if light else "rgba(4,12,20,62)",
        control_bg="rgba(255,255,255,113)" if light else "rgba(192,225,242,18)",
        control_hover="rgba(255,255,255,185)" if light else "rgba(192,225,242,38)",
        soft_border="rgba(77,113,137,42)" if light else "rgba(191,222,236,24)",
        focus_halo=_tokens["accent"],
        primary_start=_tokens["accent_hover"],
        primary_end=_tokens["accent"],
    )


def theme(value="daiqing-dark"):
    if isinstance(value, int) and not isinstance(value, bool):
        value = THEME_IDS[value] if 0 <= value < len(THEME_IDS) else THEME_IDS[0]
    return THEMES.get(value, THEMES[THEME_IDS[0]]) if isinstance(value,str) else THEMES[THEME_IDS[0]]


def theme_for(widget):
    while widget is not None:
        identifier = widget.property("dqTheme")
        if identifier in THEMES:
            return THEMES[identifier]
        widget = widget.parentWidget()
    return theme()


def status_colors(tokens, status):
    return {
        "等待": (tokens["panel"], tokens["text"]),
        "导出中": (tokens["accent"], tokens["accent_text"]),
        "完成": (tokens["good_bg"], tokens["good"]),
        "部分完成": (tokens["warn_bg"], tokens["warn"]),
        "中断": (tokens["warn_bg"], tokens["warn"]),
        "失败": (tokens["danger_bg"], tokens["danger"]),
    }.get(status, (tokens["panel"], tokens["text"]))


def stylesheet(value):
    t = theme(value)
    check = ROOT / ("check-light.svg" if t is THEMES["daiqing-light"] or t is THEMES["liquid-light"] else "check-dark.svg")
    arrow = ROOT / ("arrow-light.svg" if t is THEMES["daiqing-light"] or t is THEMES["liquid-light"] else "arrow-dark.svg")
    qss = (ROOT / "glass.qss").read_text(encoding="utf-8")
    replacements = dict(t, check=check.as_posix().replace('"', '\\"'), arrow=arrow.as_posix().replace('"', '\\"'))
    for key, val in replacements.items():
        qss = qss.replace("{{" + key + "}}", val)
    if "{{" in qss:
        raise RuntimeError("Missing design token")
    return qss


def apply_theme(root, value="daiqing-dark"):
    from .qt import QtCore, QtGui
    if isinstance(value, int) and not isinstance(value, bool):
        value = THEME_IDS[value] if 0 <= value < len(THEME_IDS) else THEME_IDS[0]
    if not isinstance(value,str) or value not in THEMES:
        value = THEME_IDS[0]
    t = THEMES[value]
    root.setProperty("dqRoot", True)
    root.setProperty("dqTheme", value)
    root.setAttribute(QtCore.Qt.WA_StyledBackground, True)
    palette = root.palette()
    palette.setColor(QtGui.QPalette.Window, QtGui.QColor(t["canvas"]))
    palette.setColor(QtGui.QPalette.WindowText, QtGui.QColor(t["text"]))
    palette.setColor(QtGui.QPalette.Base, QtGui.QColor(t["input"]))
    palette.setColor(QtGui.QPalette.Text, QtGui.QColor(t["text"]))
    root.setPalette(palette)
    root.setAutoFillBackground(True)
    root.setStyleSheet(stylesheet(value))
    from .material import setup_material
    setup_material(root,value)
    root.update()
    return value
