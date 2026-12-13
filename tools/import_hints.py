#!/usr/bin/env python3
"""Import the hints from a database dump of the old competition website into hints.yaml files.

    python3 tools/import_hints.py hint-dump.sql

The dump contains the table contests_task (also tasks of other competitions, which are skipped)
with the columns susi_small_hint and susi_big_hint: HTML generated from markdown by the old site.
Every task is matched to a problem folder by its title and number (the rounds of the dump are
matched by the majority of their tasks). The HTML is converted back to markdown with pandoc,
pictures `obrazky/X.png` point to the file with the same name in the problem folder (also with
another extension, e.g. the SVG source of a PNG) and their size is taken from the old max-height.

In 2021/22 – 2023/24 the small hint of an objavné kolo was one common document for the whole round
(<round>/small-hint.md); the dump has only links to it there, they are stored as `small: null`
with `common: true`.

Output: <year>/<part>/<round>/hints.yaml, one entry per problem number. Run once; the files are
then edited by hand.
"""

import collections
import html as html_lib
import glob
import os
import re
import subprocess
import sys
import unicodedata

import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from deparse import aspect  # noqa: E402  (width/height ratio of a picture)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def unescape(s):
    """PostgreSQL COPY text format"""
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "", "\\": "\\"}.get(m[1], m[1]), s)


def norm(s):
    s = s.replace("♠️", "♠").replace("$\\spadesuit\\spadesuit$", "♠♠")
    return re.sub(r"[^a-z0-9♠]+", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())


def read_dump(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if line.startswith("COPY") or len(f) < 17:
            continue
        rows.append({"name": unescape(f[1]), "round": int(f[2]), "number": int(f[3]),
                     "big": unescape(f[14]).strip(), "small": unescape(f[15]).strip()})
    return rows


def local_picture(folder, src):
    """obrazky/x.png → the file x.* in the problem folder (same extension preferred)"""
    name = os.path.basename(src)
    if os.path.exists(os.path.join(folder, name)):
        return name
    stem = os.path.splitext(name)[0]
    found = sorted(f for f in os.listdir(folder) if os.path.splitext(f)[0] == stem)
    return found[0] if found else None


FIGURE = re.compile(r"<figure[^>]*>\s*<img\s([^>]*?)/?>\s*(?:<figcaption[^>]*>(.*?)</figcaption>\s*)?</figure>", re.S)


def attr(attrs, name):
    m = re.search(rf'{name}="([^"]*)"', attrs)
    return m[1] if m else ""


MATH = re.compile(r'<span class="math (inline|display)">\\\\?([(\[])(.*?)\\\\?[)\]]</span>', re.S)
RAW_MATH = re.compile(r"\$([^$<>\n]*\\[a-zA-Z][^$<>\n]*)\$")  # TeX the old site left unrendered


WIDTH = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)\{width=\"([\d.]+mm)\"\}")


def known_widths(rdir):
    """picture widths chosen by hand: the old hint.md files, or the current hints.yaml (kept on a re-run)"""
    widths = {}
    for f in glob.glob(os.path.join(rdir, "*", "hint.md")) + [os.path.join(rdir, "hints.yaml")]:
        if os.path.exists(f):
            for name, w in WIDTH.findall(open(f).read()):
                widths.setdefault(name, w)
    return widths


def to_markdown(html, folder, report, where, widths):
    """HTML → markdown; pictures and math are replaced by placeholders, pandoc would escape them"""
    keep = []

    def placeholder(md):
        keep.append(md)
        return f"XKEEP{len(keep) - 1}X"

    def figure(m):
        src, alt, caption = attr(m[1], "src"), attr(m[1], "alt"), (m[2] or "").strip()
        pic = local_picture(folder, src)
        if not pic:
            report.append(f"{where}: obrázok {os.path.basename(src)} chýba")
            return f"<p>{placeholder('*(Obrázok k nápovede sa nezachoval.)*')}</p>"
        size = f'{{width="{widths[pic]}"}}' if pic in widths else ""
        h = None if size else re.search(r"max-height:\s*calc\(1\.5\s*\*\s*([\d.]+)mm\)", m[1])
        if h:
            a = aspect(os.path.join(folder, pic))
            if a:
                size = f'{{width="{min(190, round(1.5 * float(h[1]) * a))}mm"}}'
        text = html_lib.unescape(re.sub(r"\s+", " ", caption or alt)).replace("[", "\\[").replace("]", "\\]")
        # a paragraph of its own → a figure with the caption
        return f"<p>{placeholder(f'![{text}]({pic}){size}')}</p>"

    def math(m):
        tex = html_lib.unescape(m[3]).strip()
        # siunitx is not available in KaTeX
        tex = re.sub(r"\\SI\{([^}]*)\}\{\\percent\}", r"\1\\,\\%", tex)
        return placeholder(f"$${tex}$$" if m[2] == "[" else f"${tex}$")

    html = FIGURE.sub(figure, html)
    html = MATH.sub(math, html)
    html = RAW_MATH.sub(lambda m: placeholder(f"${html_lib.unescape(m[1])}$"), html)
    html = html.replace("\\_", "_")
    html = html.replace('href="mapy.cz"', 'href="https://mapy.cz"')
    html = re.sub(r"<(https?://[^>\s]+)>", r'<a href="\1">\1</a>', html)  # markdown autolink left as is
    out = subprocess.run(["pandoc", "-f", "html", "-t", "markdown-raw_html-native_divs-native_spans",
                          "--wrap=preserve"], input=html, capture_output=True, text=True, check=True).stdout
    out = re.sub(r"XKEEP(\d+)X", lambda m: keep[int(m[1])], out)
    return out.strip()


def main():
    rows = read_dump(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "hint-dump.sql"))
    problems = collections.defaultdict(list)  # normalized title → problem folders
    for meta in glob.glob(os.path.join(ROOT, "20*/*/*/*/meta.yaml")):
        folder = os.path.dirname(meta)
        problems[norm(yaml.safe_load(open(meta))["title"])].append(folder)
    votes = collections.defaultdict(collections.Counter)
    for r in rows:
        for folder in problems.get(norm(r["name"]), []):
            if int(os.path.basename(folder)[:2]) == r["number"]:
                votes[r["round"]][os.path.dirname(folder)] += 1
    rounds = {rid: c.most_common(1)[0][0] for rid, c in votes.items() if c.most_common(1)[0][1] >= 2}

    report = []
    for rid, rdir in sorted(rounds.items(), key=lambda x: x[1]):
        out, widths = {}, known_widths(rdir)
        for r in sorted((r for r in rows if r["round"] == rid), key=lambda r: r["number"]):
            [folder] = glob.glob(os.path.join(rdir, f"{r['number']:02d}-*"))
            where = f"{os.path.relpath(folder, ROOT)}"
            entry = {"title": r["name"].replace("♠️", "♠")}
            for kind in ("small", "big"):
                html = r[kind]
                if "btn-statements" in html:  # links to the common document of an objavné kolo
                    entry[kind] = None
                    entry["common"] = True
                elif html:
                    entry[kind] = to_markdown(html, folder, report, f"{where} ({kind})", widths) or None
                    if not entry[kind]:
                        report.append(f"{where}: {kind} – prázdny po prevode z HTML")
                else:
                    entry[kind] = None
                    report.append(f"{where}: {kind} chýba")
            out[r["number"]] = entry
        missing = sorted(set(int(os.path.basename(f)[:2]) for f in glob.glob(os.path.join(rdir, "[0-9][0-9]-*")))
                         - set(out))
        report += [f"{os.path.relpath(rdir, ROOT)}: šifra {n} nie je v dumpe" for n in missing]
        with open(os.path.join(rdir, "hints.yaml"), "w") as f:
            f.write("# Nápovedy zo stránky súťaže (tools/import_hints.py), kľúč je číslo šifry.\n"
                    "# small / big: malá / veľká nápoveda v markdowne, null = nezachovala sa;\n"
                    "# common: malá nápoveda bola spoločná pre celé kolo (small-hint.md v priečinku kola).\n")
            yaml.dump(out, f, allow_unicode=True, sort_keys=False, width=1000, default_style=None,
                      Dumper=LiteralDumper)
    print(f"{len(rounds)} rounds", file=sys.stderr)
    print("\n".join(report) or "nothing missing", file=sys.stderr)


class LiteralDumper(yaml.SafeDumper):
    pass


def _str(dumper, s):
    return dumper.represent_scalar("tag:yaml.org,2002:str", s, style="|" if "\n" in s else None)


LiteralDumper.add_representer(str, _str)

if __name__ == "__main__":
    main()
