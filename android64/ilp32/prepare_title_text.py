"""Externalize the two ASMC title text seams before optimization."""
import json
from compile import ROOT


source = "src/ui/menus/unit020b797c.cpp"
text = (ROOT / "decomp" / source).read_text(encoding="utf-8")
rows = []
for signature in ("void MenuText_DrawGlyph(int plane, int glyph)", "void MenuText_DrawString(int plane, u8 *s, int mode)"):
    start = text.index(signature + " {"); brace = text.index("{", start); depth = 1; end = brace + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}"); end += 1
    rows.append({"before": text[start:end], "after": signature + "; /* ASMC: game_title_text.cpp */"})
(ROOT / "android64/ilp32/title_text_externalize.json").write_text(json.dumps({source: rows},indent=2),encoding="utf-8")
