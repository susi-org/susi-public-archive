#!/usr/bin/env python3
"""Convert the custom markdown of the old SuŠi repositories into plain pandoc markdown (web version).

Custom line commands (always at the start of a line, see README.md of the source repositories):
  @L<text>   LaTeX/PDF only        → dropped (also @L@P… pictures meant only for the PDF)
  @H<text>   HTML/web only         → kept (the rest of the line is processed again, e.g. @H@P{…})
  @P{name}{pdf-ext}{web-ext}{height}{caption}{ref}
             picture; the size is its HEIGHT on the A4 page
                                   → ![caption](name.web-ext){width="W"} with W from the aspect ratio
  @Y{id}     YouTube video         → link to the video

Usage: deparse.py [--pdf] FILE   (run in the directory of FILE; prints the result to stdout)
  --pdf   the PDF version: keep @L lines, drop @H lines
"""

import re
from os.path import exists
from sys import argv, exit, stderr

PICTURE_EXTS = ("png", "jpg", "jpeg", "gif", "svg")
MAX_WIDTH_MM = 190  # text width of the A4 page


def aspect(path):
    """width / height of a picture, None if unknown"""
    if path.endswith(".svg"):
        head = open(path, errors="ignore").read(20000)
        tag = re.search(r"<svg\b[^>]*>", head, re.S)
        tag = tag[0] if tag else ""
        vb = re.search(r'viewBox\s*=\s*"([^"]+)"', tag)
        if vb:
            nums = [float(x) for x in re.split(r"[\s,]+", vb[1].strip())]
            if len(nums) == 4 and nums[3]:
                return nums[2] / nums[3]
        w = re.search(r'\swidth\s*=\s*"([\d.]+)', tag)
        h = re.search(r'\sheight\s*=\s*"([\d.]+)', tag)
        if w and h and float(h[1]):
            return float(w[1]) / float(h[1])
        return None
    from PIL import Image
    with Image.open(path) as im:
        return im.width / im.height


def picture(line):
    args = re.findall(r"\{([^{}]*)\}", line)
    args += [""] * (6 - len(args))
    name, _pdf_ext, web_ext, size, caption, ref = args[:6]
    candidates = [web_ext] + [e for e in PICTURE_EXTS if e != web_ext]
    for ext in candidates:
        if ext and exists(f"{name}.{ext}"):
            attrs = []
            if ref:
                attrs.append(ref if ref.startswith("#") else "#" + ref)
            if size:
                m = re.fullmatch(r"([\d.]+)\s*mm", size.strip())
                ratio = aspect(f"{name}.{ext}") if m else None
                if ratio:
                    width = min(float(m[1]) * ratio, MAX_WIDTH_MM)
                    attrs.append(f'width="{round(width)}mm"')
                else:
                    attrs.append(f'height="{size}"')
            return f"![{caption}]({name}.{ext})" + ("{" + " ".join(attrs) + "}" if attrs else "")
    print(f"missing picture {name} in {argv[1]}", file=stderr)
    exit(1)


def convert(line):
    web, pdf = ("@H", "@L") if not PDF else ("@L", "@H")
    if line.startswith(pdf):
        return None
    if line.startswith(web):
        return convert(line[2:].lstrip() if line[2:].lstrip().startswith("@") else line[2:])
    if line.startswith("@Y"):
        video = re.findall(r"\{([^{}]*)\}", line)[0]
        return f"<https://www.youtube.com/watch?v={video}>"
    if line.startswith("@P"):
        return picture(line)
    return line


if __name__ == "__main__":
    PDF = argv[1] == "--pdf"
    if PDF:
        argv.pop(1)
    with open(argv[1]) as f:
        for line in f.read().splitlines():
            out = convert(line.rstrip("\n"))
            if out is not None:
                print(out)
