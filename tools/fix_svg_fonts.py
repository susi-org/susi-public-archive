#!/usr/bin/env python3
"""Give SVG pictures font fallbacks that exist on every system.

Many pictures were drawn with fonts that browsers usually lack (Minion Pro, Calibri, Oswald, …),
which makes the browser use its default font (often a serif one) and the text may then
overflow its boxes. Each font-family value is replaced by a stack: the original font first
(used when it is installed), then a similar font with (nearly) the same metrics that is present
on Windows / macOS (Times New Roman, Arial, Courier New, …), its metric-compatible free
equivalent on Linux (Liberation …) and the generic family.

    python3 tools/fix_svg_fonts.py FILE.svg …      (rewrites the files in place, idempotent)
    python3 tools/fix_svg_fonts.py --list FILE.svg …   (only prints the fonts that would change)
"""

import re
import sys
from pathlib import Path

SERIF = ["Times New Roman", "Times", "Liberation Serif", "serif"]
SANS = ["Arial", "Helvetica", "Liberation Sans", "sans-serif"]
NARROW = ["Arial Narrow", "Liberation Sans Narrow", "Helvetica Neue", "sans-serif"]
MONO = ["Courier New", "Courier", "Liberation Mono", "monospace"]

# original family (lower case) → fallbacks
FALLBACKS = {
    "minion pro": SERIF,
    "apple garamond": ["Garamond"] + SERIF,
    "cambria": ["Caladea", "Georgia"] + SERIF,
    "cmr17": ["Latin Modern Roman", "CMU Serif"] + SERIF,
    "papyrus": SERIF,
    "mnsymbol12": ["Cambria Math", "STIX Two Math"] + SERIF,
    "z003": ["URW Chancery L", "Apple Chancery", "Monotype Corsiva", "cursive"],
    "calibri": ["Carlito"] + SANS,
    "aptos": ["Calibri", "Carlito"] + SANS,
    "source sans pro": ["Source Sans 3"] + SANS,
    "ubuntu": SANS,
    "roboto": SANS,
    "shantell sans": ["Comic Sans MS", "Comic Neue"] + SANS,
    "franklin gothic demi": ["Franklin Gothic Medium"] + NARROW,
    "oswald": NARROW,
    "marsden condensed": NARROW,
    "consolas": MONO,
    "noto sans mono": ["DejaVu Sans Mono"] + MONO,
    "fira code": MONO,
    "nasin-nanpa": SANS,  # sitelen pona font, here used only for Latin letters
}
GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"}


def css_name(name, quote):
    """unquoted names are valid CSS if every word is an identifier (does not start with a digit)"""
    if all(re.match(r"[A-Za-z_-]", w) for w in name.split()):
        return name
    return f"{quote}{name}{quote}"


def new_stack(value, quote="'"):
    """'Calibri, Calibri_MSFontService, sans-serif' → 'Calibri, Carlito, Arial, …'; None if no change"""
    names = [n.strip().strip("'\"") for n in value.split(",") if n.strip()]
    if not names or names[0].lower() not in FALLBACKS:
        return None
    first = names[0]
    if names[-1].lower() in GENERIC and len(names) > 2 and names[1] in FALLBACKS.get(first.lower(), []):
        return None  # already fixed
    stack = [first] + [n for n in FALLBACKS[first.lower()] if n.lower() != first.lower()]
    return ", ".join(css_name(n, quote) for n in stack)


ATTR = re.compile(r"""(font-family\s*=\s*)(["'])(.*?)\2""")
PROP = re.compile(r"""(font-family\s*:\s*)([^;"}<]+?)(\s*(?:;|"|}|<|$))""", re.M)


def fix(text, changed):
    def attr(m):
        s = new_stack(m[3], "'" if m[2] == '"' else '"')
        if s is None:
            return m[0]
        changed.add(m[3])
        return f"{m[1]}{m[2]}{s}{m[2]}"

    def prop(m):
        val = m[2].replace("&quot;", '"')
        s = new_stack(val)
        if s is None:
            return m[0]
        changed.add(val)
        return f"{m[1]}{s}{m[3]}"

    return PROP.sub(prop, ATTR.sub(attr, text))


def main():
    args = sys.argv[1:]
    dry = "--list" in args
    for name in (a for a in args if a != "--list"):
        p = Path(name)
        text = p.read_text()
        changed = set()
        out = fix(text, changed)
        if changed:
            print(f"{p}: {', '.join(sorted(changed))}")
            if not dry:
                p.write_text(out)


if __name__ == "__main__":
    main()
