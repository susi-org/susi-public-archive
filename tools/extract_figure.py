#!/usr/bin/env python3
"""Extract the figure of one problem from a round PDF as SVG (text converted to paths).

Many SVG pictures in the year folders contain text in fonts that browsers do not have (Minion Pro, Calibri,
…); with a fallback font the text overflows and gets clipped. The PDFs from the old website were made on a
computer with those fonts, so the figure is taken from there instead.

    tools/extract_figure.py PDF "2.6 Mimozemská" OUT.svg [--nth N]

The figure = all vector drawings and images between the heading of the problem and the next heading
(continuing on the next page if there is nothing on the page of the heading), plus text lines that overlap
them. With --all, all text between the headings is included too (for statements that are only the figure; in
the PDFs the text of a picture is often real text). With --nth N only the N-th group of drawings (separated vertically by text) is taken (1-based).
Prints the width of the figure in mm (its size in the PDF). Needs PyMuPDF.
"""

import argparse
import re

import pymupdf

HEADING = re.compile(r"^(\d\.\d+|.+ – \d) \S")


def headings(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            text = "".join(s["text"] for s in l["spans"]).strip()
            size = max(s["size"] for s in l["spans"])
            if HEADING.match(text) and size > 11:
                out.append((pymupdf.Rect(l["bbox"]), text))
    return out


def figure_parts(page, y0, y1):
    H = page.rect.height
    rects = [d["rect"] for d in page.get_drawings()]
    rects += [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    rects = [r for r in rects if r.y0 >= y0 - 1 and r.y1 <= y1 + 1 and 60 < r.y0 and r.y1 < H - 60
             and not (r.height < 1.5 and r.width > page.rect.width * 0.8)]  # not rules across the page
    return rects


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("heading", help="start of the heading line, e.g. '2.6 Mimozemská'")
    ap.add_argument("out")
    ap.add_argument("--nth", type=int)
    ap.add_argument("--page", type=int, help="take everything on this page (1-based) instead, except the footer")
    ap.add_argument("--until-image", action="store_true", help="stop at the first raster image below the heading")
    ap.add_argument("--skip", type=int, default=0, help="with --all: skip the first N text lines (intro text)")
    ap.add_argument("--all", action="store_true",
                    help="the statement is only the figure: take all drawings and text between the headings")
    a = ap.parse_args()
    doc = pymupdf.open(a.pdf)
    for pno, page in enumerate(doc):
        hs = headings(page)
        mine = [h for h in hs if h[1].startswith(a.heading)]
        if mine:
            break
    else:
        raise SystemExit(f"heading {a.heading!r} not found")
    top = mine[0][0].y1
    below = [h[0].y0 for h in hs if h[0].y0 > top + 2]
    bottom = min(below) if below else page.rect.height
    if a.page:
        pno, page = a.page - 1, doc[a.page - 1]
        top, bottom, below, a.all = 0, page.rect.height, [0], True
    if a.until_image:
        imgs = [pymupdf.Rect(i["bbox"]).y0 for i in page.get_image_info() if pymupdf.Rect(i["bbox"]).y0 > top]
        bottom = min(imgs + [bottom]) - 1
    nonlocal_top = [top]

    def text_lines(page, top, bottom):
        out = []
        for b in page.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                r = pymupdf.Rect(l["bbox"])
                text = "".join(s["text"] for s in l["spans"])
                if "trojsten.sk" in text:  # page footer
                    continue
                if r.y0 >= top + 1 and r.y1 <= bottom - 1 and 60 < r.y0 and r.y1 < page.rect.height - 60:
                    out.append(r)
        out.sort(key=lambda r: r.y0)
        if a.skip:
            ys = sorted({round(r.y0) for r in out})[:a.skip]
            out = [r for r in out if round(r.y0) not in ys]
            nonlocal_top[0] = max(nonlocal_top[0], max(ys) + 2) if ys else nonlocal_top[0]
        return out

    if a.all:
        tl = text_lines(page, top, bottom)
        top = nonlocal_top[0]
        rects = figure_parts(page, top, bottom) + tl
    else:
        rects = figure_parts(page, top, bottom)
    if not rects and not below and pno + 1 < len(doc):
        page = doc[pno + 1]
        hs = headings(page)
        bottom = min([h[0].y0 for h in hs] or [page.rect.height])
        top = 0
        rects = figure_parts(page, top, bottom) + (text_lines(page, top, bottom) if a.all else [])
    if not rects:
        raise SystemExit("no figure found")
    # group the drawings into vertically separated blocks
    rects.sort(key=lambda r: r.y0)
    groups = [pymupdf.Rect(rects[0])]
    for r in rects[1:]:
        if r.y0 <= groups[-1].y1 + 12:
            groups[-1] |= r
        else:
            groups.append(pymupdf.Rect(r))
    if a.nth:
        box = groups[a.nth - 1]
    else:
        box = groups[0]
        for g in groups[1:]:
            box |= g
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            r = pymupdf.Rect(l["bbox"])
            if r.intersects(box) and r.y0 >= top - 1 and r.y1 <= bottom + 1:
                box |= r
    box = (box + (-1.5, -1.5, 1.5, 1.5)) & page.rect
    page.set_cropbox(box)
    svg = page.get_svg_image(text_as_path=True)
    open(a.out, "w").write(svg)
    print(f"page {pno + 1}, {len(groups)} group(s), width {box.width / 72 * 25.4:.0f} mm, "
          f"height {box.height / 72 * 25.4:.0f} mm")


if __name__ == "__main__":
    main()
