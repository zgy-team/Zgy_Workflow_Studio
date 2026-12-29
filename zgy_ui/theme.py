# -*- coding: utf-8 -*-
"""Semantic colors and scope-local glass styles. No Maya dependency."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent / "resources"
PALETTE = json.loads((ROOT / "daiqing_palette.json").read_text(encoding="utf-8"))["rgb"]
THEME_IDS = ("daiqing-dark", "heritage", "liquid-dark")
_LEGACY_IDS = ("daiqing-dark", "daiqing-light", "heritage", "liquid-dark", "liquid-light")
_RETIRED = {"daiqing-light":"daiqing-dark", "liquid-light":"liquid-dark"}
# Palette colors are imported verbatim; derived surfaces and semantic warning
# colors keep text legible against glass layers. Never use app-wide QSS.
THEMES = {
    "daiqing-dark": dict(label="黛青 · 扁平", canvas=PALETTE["800"], base=PALETTE["900"],
        glow=PALETTE["600"], surface="#103146", panel="#143C50", input="#092538",
        border="#396078", highlight="#739CB4", text="#EAF7FC", muted="#B4CCDA",
        subtle="#85B3CB", accent=PALETTE["100"], accent_text="#001325", accent_hover=PALETTE["50"],
        selected="#254D60", disabled="#768FA1", good="#A8DCC7", good_bg="#174A46",
        warn="#F1D29B", warn_bg="#52442F", danger="#F7BBC0", danger_bg="#512C3C",
        danger_border="#A85867", glass="rgba(46,90,111,42)", glass_edge="rgba(133,179,203,67)",
        glass_top="rgba(97,142,165,82)", glass_bottom="rgba(19,65,85,108)"),
    "heritage": dict(label="藏青 · 扁平", canvas="#17242E", base="#111C25",
        glow="#2C3E50", surface="#22323F", panel="#2C3E50", input="#192934",
        border="#415361", highlight="#C8A276", text="#F2E8D5", muted="#C5C7BD",
        subtle="#C8A276", accent="#D4AF37", accent_text="#17242E", accent_hover="#E6C86D",
        selected="#38434A", disabled="#8C969E", good="#D2E3BB", good_bg="#4A5F44",
        warn="#E6BD8D", warn_bg="#5B4937", danger="#F5B6BA", danger_bg="#462F36",
        danger_border="#9D2933", glass="rgba(44,62,80,100)", glass_edge="rgba(200,162,118,54)",
        glass_top="rgba(200,162,118,50)", glass_bottom="rgba(44,62,80,98)")
}


# Optical themes are opt-in; legacy material IDs and indices are preserved.
THEMES["liquid-dark"] = dict(THEMES["daiqing-dark"],label="Liquid Glass",
    canvas="#091526",base="#050A14",glow="#2E5A6F",surface="#203344",panel="#1A2A3A",
    input="#101C2A",border="#436273",highlight="#9FC4D6",text="#F3FAFF",muted="#C5DCE7",
    subtle="#B2D1DF",accent="#D1F3FF",accent_text="#102637",accent_hover="#EDFCFF",
    selected="#3B5868")
# Derived UI material colors. Primary / status colors retain accessible contrast.
for _id,_tokens in THEMES.items():
    liquid=_id=="liquid-dark"
    _tokens.update(
        field_bg="rgba(4,12,20,62)" if liquid else _tokens["input"],
        control_bg="rgba(192,225,242,18)" if liquid else _tokens["panel"],
        control_hover="rgba(192,225,242,38)" if liquid else _tokens["selected"],
        soft_border="rgba(191,222,236,24)" if liquid else _tokens["border"],
        focus_halo=_tokens["accent"],
        primary_start=_tokens["accent_hover"] if liquid else _tokens["accent"],
        primary_end=_tokens["accent"],
    )
    if not liquid:
        _tokens.update(glass=_tokens["surface"],glass_top=_tokens["surface"],
                       glass_bottom=_tokens["surface"],glass_edge=_tokens["border"])

def normalize_theme(value):
    # Retired stored IDs and historical integer indexes resolve to one live theme.
    if isinstance(value,int) and not isinstance(value,bool):
        value=_LEGACY_IDS[value] if 0<=value<len(_LEGACY_IDS) else THEME_IDS[0]
    value=_RETIRED.get(value,value) if isinstance(value,str) else THEME_IDS[0]
    return value if value in THEMES else THEME_IDS[0]

def theme(value="daiqing-dark"):
    return THEMES[normalize_theme(value)]

def is_liquid(widget):
    return theme_for(widget) is THEMES["liquid-dark"]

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
    check = ROOT / "check-dark.svg"
    arrow = ROOT / "arrow-dark.svg"
    qss = (ROOT / "glass.qss").read_text(encoding="utf-8")
    replacements = dict(t, check=check.as_posix().replace('"', '\\"'), arrow=arrow.as_posix().replace('"', '\\"'))
    for key, val in replacements.items():
        qss = qss.replace("{{" + key + "}}", val)
    if "{{" in qss:
        raise RuntimeError("Missing design token")
    return qss


def apply_theme(root, value="daiqing-dark"):
    from .qt import QtCore, QtGui
    value = normalize_theme(value)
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
