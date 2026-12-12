#!/usr/bin/env python3
"""Rebuild the PDF of one round (problems or solutions) from the markdown in the year folders.

Only for PDFs from the old website that are broken (missing pictures, wrong content). The other PDFs are kept
as they were published. The title block (edition, round, hint deadlines) is copied from the old PDF.

    tools/build_round_pdf.py 2020_21/1-zima/1-kolo problems [--out FILE]
    tools/build_round_pdf.py 2021_22/1-zima/1-kolo solutions

Problems whose source in the old repositories (01..05, not in git) has PDF-only lines (@L) are converted
from there with `deparse.py --pdf`, the others from the markdown in the year folder.
Needs pandoc, xelatex (with the siunitx package), rsvg-convert (SVG pictures) and pdftotext.
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SOURCE_REPOS = {"2020_21": "01", "2021_22": "02", "2022_23": "03", "2023_24": "04", "2024_25": "05"}
PARTS = {"1-zima": 1, "2-leto": 2}


def tex_escape(s):
    return re.sub(r"([&%$#_{}])", r"\\\1", s).replace("~", r"\textasciitilde{}")


def joined(names):
    names = [r"\textbf{" + tex_escape(n) + "}" for n in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " a " + names[-1]


def old_title_block(pdf):
    """edition line, heading and the lines under it (hint deadlines, end of the round) from the old PDF"""
    lines = [l.strip() for l in subprocess.run(["pdftotext", "-l", "1", str(pdf), "-"], capture_output=True,
                                                text=True, check=True).stdout.splitlines() if l.strip()]
    edition = lines[1]
    i = next(i for i, l in enumerate(lines) if l.startswith(("Zadania", "Riešenia")))
    heading, sub = lines[i], []
    for l in lines[i + 1:]:
        if not l.startswith(("Termín", "Koniec")):
            break
        sub.append(l)
    return edition, heading, sub


def source_dir(prob):
    year, part, rnd = prob.parts[-4:-1]
    repo = ROOT / SOURCE_REPOS[year] / str(PARTS[part])
    rdir = repo / ("outdoor" if rnd == "objavne-kolo" else rnd.split("-")[0])
    return rdir / prob.name.split("-", 1)[0]


def body_markdown(prob, name, pdf_mode):
    src = source_dir(prob) / f"{name}.md"
    if src.exists() and re.search(r"^@[LH]", src.read_text(), re.M):
        md = subprocess.run([sys.executable, "-I", str(ROOT / "deparse.py"), "--pdf", src.name], cwd=src.parent,
                            capture_output=True, text=True, check=True).stdout
        note = f"{src.relative_to(ROOT)} (PDF version)"
    else:
        md = (prob / f"{name}.md").read_text()
        note = str((prob / f"{name}.md").relative_to(ROOT))
    if name == "solution":
        md = re.sub(r"\AAutori?:.*\n+", "", md)
    # pictures relative to the problem folder
    md = re.sub(r"\]\((?!https?:|#|/)([^)\s]+)\)", lambda m: f"]({(prob / m[1]).as_posix()})", md)
    md = re.sub(r'(src|poster)="(?!https?:)([^"]+)"', lambda m: f'{m[1]}="{(prob / m[2]).as_posix()}"', md)
    return md, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("round", help="round folder, e.g. 2020_21/1-zima/1-kolo")
    ap.add_argument("kind", choices=["problems", "solutions"])
    ap.add_argument("--out", help="output PDF (default: the PDF in problems/ or solutions/)")
    a = ap.parse_args()
    rdir = (ROOT / a.round).resolve()
    link = rdir / f"{a.kind}.pdf"
    target = Path(a.out) if a.out else link.resolve()
    old = link.resolve()
    edition, heading, sub = old_title_block(old)
    if a.kind == "solutions":
        sub = []
    rmeta = yaml.safe_load((rdir / "meta.yaml").read_text())
    objavne = rdir.name == "objavne-kolo"
    rno = old.name.split("-")[2]

    parts = []
    for prob in sorted(d for d in rdir.iterdir() if d.is_dir()):
        pm = yaml.safe_load((prob / "meta.yaml").read_text())
        n = int(prob.name.split("-", 1)[0])
        label = f"{tex_escape(rmeta.get('theme') or '')} -- {n}" if objavne else f"{rno}.{n}"
        if a.kind == "problems":
            right = "kategórie " + joined(pm.get("categories") or []) if pm.get("categories") else ""
            md, note = body_markdown(prob, "problem", True)
        else:
            first = (prob / "solution.md").read_text().split("\n", 1)[0]
            authors = re.sub(r"^Autori?:\s*", "", first).strip()
            right = "vzorák " + joined([x.strip() for x in authors.split(",")]) if authors and authors != "???" else ""
            md, note = body_markdown(prob, "solution", True)
        print(f"  {label} {pm['title']}: {note}", file=sys.stderr)
        title = pm["title"] if "$" in pm["title"] else tex_escape(pm["title"])
        parts.append(f"```{{=latex}}\n\\sifra{{{label}}}{{{title}}}{{{right}}}\n```\n\n{md.strip()}\n")

    with tempfile.TemporaryDirectory(prefix="susi-pdf-") as tmp:
        src = Path(tmp) / "round.md"
        src.write_text("\n\n".join(parts))
        meta = Path(tmp) / "meta.yaml"
        meta.write_text(yaml.safe_dump({"edition": edition, "heading": heading, "subheading": sub,
                                        "fonts": str(ROOT / "files" / "fonts"), "logos": str(ROOT / "files")},
                                       allow_unicode=True))
        subprocess.run(["pandoc", str(src), "-f", "markdown", "--metadata-file", str(meta),
                        "--template", str(ROOT / "tools" / "pdf" / "round.latex"), "--pdf-engine=xelatex",
                        "--resource-path", str(rdir), "-o", str(target)], check=True, cwd=tmp)
    print(f"written {target}", file=sys.stderr)


if __name__ == "__main__":
    main()
