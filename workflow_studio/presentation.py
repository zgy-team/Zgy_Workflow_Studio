"""Shared presentation helpers, without importing a second root UI."""
def inherited_theme(widget):
    from zgy_ui.theme import THEME_IDS
    while widget is not None:
        key=widget.property("dqTheme")
        if key in THEME_IDS:return key
        widget=widget.parentWidget()
    return "liquid-dark"
