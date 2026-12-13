#!/usr/bin/env python3
"""Generate the Hugo content of the archive website from the year folders.

    <year>/<part>/<round>/<NN-Title>/{problem,solution}.md, meta.yaml, pictures
    <year>/<part>/<round>/meta.yaml                 deadline, theme (objavné kolo)
    <year>/<part>/<round>/hints.yaml                small and big hints (tools/import_hints.py)
    <year>/<part>/<round>/small-hint.md             common small hint of an objavné kolo, its pictures
    problems/*.pdf, solutions/*.pdf, results/*.csv, files/

  → site/content/   (generated, not in git; the hand-written pages are in site/pages)
  → site/data/rounds.json, site/data/overview.json (home page table of missing parts)
  → docs/missing-hints.md

Known problems of a problem or a round (missing pictures, dead websites, …) are listed in its
meta.yaml under `issues:`; missing solutions, hints and authors are detected automatically.

Markdown is converted to HTML with pandoc (math is left as TeX and rendered by Hugo with KaTeX).
Run from anywhere: python3 tools/build_site.py
"""

import csv
import html
import json
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
CONTENT = SITE / "content"

PARTS = {"1-zima": ("zima", "Zimná časť", 1), "2-leto": ("leto", "Letná časť", 2)}
ROUNDS = {  # folder → (slug, name, order, number in the PDF/results file names is taken from the folder)
    "1-kolo": ("1-kolo", "1. kolo"),
    "2-kolo": ("2-kolo", "2. kolo"),
    "objavne-kolo": ("objavne-kolo", "Objavné kolo"),
    "3-kolo": ("3-kolo", "3. kolo"),  # only 2022/23 summer, after its objavné kolo (also the column order)
}
# number of the round in the PDF and results file names (2022/23 summer: objavné kolo was the 2nd round)
PICTURE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
FILE_DESCRIPTIONS = {
    "pomocka.pdf": "Šifrovacia pomôcka – prehľad bežných šifrovacích systémov na jednej strane (klávesnica, morseovka, vlajky, …)",
    "logo-susi.svg": "Logo SuŠi (SVG)",
    "logo-susi.png": "Logo SuŠi (PNG)",
    "logo-susi.pdf": "Logo SuŠi (PDF)",
    "logo-trojsten.svg": "Logo Trojstenu (SVG)",
    "logo-trojsten.pdf": "Logo Trojstenu (PDF)",
    "susi_background.webp": "Pozadie stránok SuŠi",
    "template.latex": "LaTeX šablóna na sádzanie zadaní a riešení (pandoc)",
}


def slugify(s):
    s = s.replace("♠♠", "piky").replace("♠", "pika")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "x"


def pandoc(md, id_prefix):
    if not md.strip():
        return ""
    out = subprocess.run(
        ["pandoc", "-f", "markdown", "-t", "html", "--math-method=katex", "--wrap=none",
         f"--id-prefix={id_prefix}"],
        input=md, capture_output=True, text=True, check=True)
    return out.stdout


def fm(data):
    return "---\n" + json.dumps(data, ensure_ascii=False, indent=1) + "\n---\n"


def round_number(round_dir, rounds_in_part):
    """Number of the round in problems/, solutions/ and results/ file names."""
    if round_dir.name != "objavne-kolo":
        return int(round_dir.name[0])
    used = {int(r.name[0]) for r in rounds_in_part if r.name != "objavne-kolo"}
    return 3 if 3 not in used else 2


def split_author(solution_md):
    first, _, rest = solution_md.partition("\n")
    m = re.match(r"Autori?:\s*(.*)", first)
    if not m:
        return [], solution_md
    authors = [a.strip() for a in m[1].split(",") if a.strip() and a.strip() != "???"]
    return authors, rest.lstrip("\n")


def referenced(md_texts, name):
    return any(name in t for t in md_texts)


def problem_types(problem_md, folder, round_slug, extra_files):
    types = []
    has_picture = bool(re.search(r"!\[[^\]]*\]\(", problem_md)) or "<img" in problem_md
    types.append("Obrázková" if has_picture else "Textová")
    if round_slug == "objavne-kolo":
        types.append("Objavná")
    special = (re.search(r"youtube\.com|youtu\.be|https?://|<audio|<video", problem_md)
               or any(f.suffix.lower() in {".mp4", ".mp3", ".wav", ".dat"} for f in extra_files))
    if special:
        types.append("Špeciálna")
    return types


PICTURE_NOTE = "Obrázok k nápovede sa nezachoval"
SMALL, BIG = "Malá nápoveda", "Veľká nápoveda"
COMMON_MISSING = "Spoločná malá nápoveda kola (text o téme) sa nezachovala."


def problem_hints(entry, common_url):
    """hints.yaml entry → list of (title, markdown), missing kinds, kinds with a missing picture"""
    hints, missing = [], []
    if entry.get("small"):
        hints.append((SMALL, entry["small"]))
    elif entry.get("common") and common_url:
        hints.append((SMALL, f"Malá nápoveda bola spoločná pre celé objavné kolo: [text o téme kola]({common_url})."))
    else:
        missing.append(SMALL)
    if entry.get("big"):
        hints.append((BIG, entry["big"]))
    else:
        missing.append(BIG)
    return hints, missing, [t for t, md in hints if PICTURE_NOTE in md]


LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def issue_html(text):
    """an issue may contain markdown links [text](url)"""
    return LINK.sub(r'<a href="\2">\1</a>', html.escape(text, quote=False))


def issue_text(text):
    return LINK.sub(r"\1", text)


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def build():
    start = time.time()
    log(f"Generating {CONTENT.relative_to(ROOT)} from the year folders")
    if CONTENT.exists():
        shutil.rmtree(CONTENT)
    CONTENT.mkdir(parents=True)
    rounds_data, missing_hints, authors_all, overview = [], [], set(), []

    years = sorted(p for p in ROOT.glob("20[0-9][0-9]_[0-9][0-9]") if p.is_dir())
    for yi, ydir in enumerate(years):
        y1, y2 = ydir.name.split("_")
        year, year_slug = f"{y1}/{y2}", f"{y1}-{y2}"
        ycontent = CONTENT / year_slug
        ycontent.mkdir()
        ycontent.joinpath("_index.md").write_text(fm({
            "title": f"Ročník {year}", "year": year, "weight": yi + 1,
            "ordinal": yi + 1, "build": {"render": "never"}}))  # all years are on the page rocniky/
        yrow = {"year": year, "url": f"rocniky/#{year_slug}", "cells": {}, "issues": [], "roundIssues": []}
        overview.append(yrow)
        for pdir in sorted(d for d in ydir.iterdir() if d.is_dir()):
            part_slug, part_name, part_no = PARTS[pdir.name]
            round_dirs = sorted(d for d in pdir.iterdir() if d.is_dir())
            # chronological order: by deadline
            meta_of = {r: yaml.safe_load((r / "meta.yaml").read_text()) for r in round_dirs}
            round_dirs.sort(key=lambda r: str(meta_of[r]["deadline"]))
            for ri, rdir in enumerate(round_dirs):
                rslug, rname = ROUNDS[rdir.name]
                rmeta = meta_of[rdir]
                rno = round_number(rdir, round_dirs)
                key = f"{ydir.name}-{part_no}-{rno}"
                section = f"{part_slug}-{rslug}"
                rcontent = ycontent / section
                rcontent.mkdir()
                pdfs = {"problems": f"pdf/zadania/{key}-p.pdf", "solutions": f"pdf/riesenia/{key}-s.pdf"}
                has_results = (ROOT / "results" / f"{key}.csv").exists()
                rtitle = f"{part_name}, {rname}"
                rweight = part_no * 10 + ri
                rinfo = {
                    "title": rtitle, "year": year, "yearSlug": year_slug, "part": part_name,
                    "partSlug": part_slug, "round": rname, "roundSlug": rslug,
                    "theme": rmeta.get("theme"), "deadline": str(rmeta["deadline"]),
                    "weight": rweight, "pdfProblems": pdfs["problems"], "pdfSolutions": pdfs["solutions"],
                    "results": f"vysledky/{slugify(year_slug + '-' + section)}/" if has_results else None,
                    "url": f"{year_slug}/{section}/",
                    "order": f"{yi:02d}{part_no}{ri}",  # chronological
                }
                rinfo["issues"] = list(rmeta.get("issues") or [])
                hints_file = rdir / "hints.yaml"
                round_hints = yaml.safe_load(hints_file.read_text()) if hints_file.exists() else {}
                small_doc = rdir / "small-hint.md"
                rinfo["smallHint"] = f"{year_slug}/{section}/mala-napoveda/" if small_doc.exists() else None
                if any(h.get("common") for h in round_hints.values()) and not small_doc.exists():
                    rinfo["issues"].append(COMMON_MISSING)
                if small_doc.exists():  # a page of the round, not listed among its problems
                    doc = small_doc.read_text()
                    hcontent = rcontent / "mala-napoveda"
                    hcontent.mkdir()
                    for f in rdir.iterdir():
                        if f.is_file() and f.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg", ".gif"} \
                                and referenced([doc], f.name):
                            shutil.copy2(f, hcontent / f.name)
                    hcontent.joinpath("index.html").write_text(fm({
                        "title": f"Malá nápoveda – {rmeta.get('theme') or rname}", "roundHint": True,
                        "year": year, "yearSlug": year_slug, "roundTitle": rtitle,
                        "build": {"list": "never"}}) + pandoc(doc, "m-") + "\n")
                rcontent.joinpath("_index.md").write_text(fm(rinfo))
                rinfo["problems"] = []
                rounds_data.append(rinfo)
                cell = {"url": rinfo["url"], "problems": 0, "noHints": 0, "partHints": 0, "issues": 0}
                yrow["cells"][f"{part_slug} {rslug}"] = cell
                for i in rinfo["issues"]:
                    yrow["roundIssues"].append({"where": rtitle, "url": rinfo["url"], "issue": issue_html(i)})
                log(f"  {year} {rtitle}")

                for prob in sorted(d for d in rdir.iterdir() if d.is_dir()):
                    pm = yaml.safe_load((prob / "meta.yaml").read_text())
                    number = int(prob.name.split("-", 1)[0])
                    title = pm["title"]
                    texts = {n: (prob / f"{n}.md").read_text() if (prob / f"{n}.md").exists() else ""
                             for n in ("problem", "solution")}
                    hints, missing, no_picture = problem_hints(
                        round_hints.get(number) or {}, rinfo["smallHint"] and "../mala-napoveda/")
                    texts["hint"] = "\n".join(md for _, md in hints)
                    authors, solution_md = split_author(texts["solution"])
                    authors_all.update(authors)
                    files = [f for f in prob.iterdir() if f.is_file() and f.suffix != ".md"
                             and f.name != "meta.yaml"]
                    used = [f for f in files if referenced(texts.values(), f.name)]
                    types = problem_types(texts["problem"], prob, rslug, [f for f in used if f.name in texts["problem"]])
                    slug = f"{number:02d}-{slugify(title)}"
                    url = f"{year_slug}/{section}/{slug}/"
                    if missing or no_picture:
                        missing_hints.append((f"{year} {rtitle}, šifra {number} – {title}",
                                              prob.relative_to(ROOT), missing, no_picture))
                    out = rcontent / slug
                    out.mkdir()
                    for f in used:  # unused files (sources of pictures, old versions) are not published
                        shutil.copy2(f, out / f.name)

                    body = ['<section class="statement" data-pagefind-weight="2">',
                            pandoc(texts["problem"], "z-"), "</section>"]
                    body.append('<section class="hints">')
                    for i, (head, md) in enumerate(hints):
                        body.append(f'<details class="hint"><summary>{html.escape(head)}'
                                    f'</summary>{pandoc(md, f"n{i}-")}</details>')
                    if len(missing) == 2:
                        body.append('<p class="missing">Nápovedy k tejto šifre v archíve chýbajú.</p>')
                    for kind in missing if len(missing) < 2 else []:
                        body.append(f'<p class="missing">{kind} k tejto šifre v archíve chýba.</p>')
                    body.append("</section>")
                    body.append('<section class="solution"><details><summary>Riešenie</summary>'
                                + pandoc(solution_md, "r-") + "</details></section>")

                    issues = list(pm.get("issues") or [])
                    if not solution_md.strip():
                        issues.insert(0, "Text riešenia sa nezachoval.")
                    if not authors:
                        issues.append("Autor riešenia nie je známy.")
                    if issues:
                        body.insert(0, '<aside class="issues" data-pagefind-ignore><b>Chýbajúce časti a iné problémy:</b><ul>'
                                    + "".join(f"<li>{issue_html(i)}</li>" for i in issues) + "</ul></aside>")
                        yrow["issues"].append({"where": f"{rtitle}, {number}.", "title": title, "url": url,
                                               "issues": [issue_html(i) for i in issues]})
                        cell["issues"] += 1
                    cell["problems"] += 1
                    cell["noHints"] += len(missing) == 2
                    cell["partHints"] += len(missing) == 1 or (bool(no_picture) and len(missing) < 2)

                    # the problems are ordered by difficulty: n-th of 8 in a normal round, n-th of 5 in objavné kolo
                    difficulty = number
                    difficulty_label = f"O{number}" if rslug == "objavne-kolo" else str(number)
                    page = {
                        "title": title, "number": number, "weight": number,
                        "year": year, "yearSlug": year_slug, "part": part_name, "round": rname,
                        "roundTitle": rtitle, "theme": rmeta.get("theme"),
                        "label": f"{rno if rslug != 'objavne-kolo' else 'O'}.{number}",
                        "difficulty": difficulty, "difficultyLabel": difficulty_label,
                        "difficultyMax": 5 if rslug == "objavne-kolo" else 8,
                        "kind": "Objavné kolo" if rslug == "objavne-kolo" else "Bežné kolo",
                        "categories": pm.get("categories") or [],
                        "points": pm.get("points"), "authors": authors, "types": types,
                        "hasHints": bool(hints), "hintsComplete": not missing and not no_picture,
                        "issues": [issue_text(i) for i in issues],
                        "pdfProblems": pdfs["problems"], "pdfSolutions": pdfs["solutions"],
                        "sort": f"{yi:02d}{part_no}{ri}{number:02d}",
                        # search page without a query: newest round first, problems of a round in order
                        "listOrder": f"{99 - yi:02d}{9 - part_no}{9 - ri}{number:02d}",
                    }
                    (out / "index.html").write_text(fm(page) + "\n".join(body) + "\n")
                    rinfo["problems"].append({"number": number, "title": title, "url": url,
                                              "authors": authors, "types": types})

                # a round where no author is known: one line in the overview instead of one per problem
                NOAUTH = "Autor riešenia nie je známy."
                mine = [i for i in yrow["issues"] if i["url"].startswith(rinfo["url"])]
                if mine and len(mine) == cell["problems"] and all(NOAUTH in i["issues"] for i in mine):
                    yrow["roundIssues"].append({"where": rtitle, "url": rinfo["url"],
                                                "issue": "Autori riešení nie sú známi."})
                    for i in mine:
                        i["issues"].remove(NOAUTH)
                    yrow["issues"] = [i for i in yrow["issues"] if i["issues"]]
                    cell["issues"] = len([i for i in yrow["issues"] if i["url"].startswith(rinfo["url"])])

    log("Results")
    build_results(rounds_data)
    log("Files")
    build_files()
    data = SITE / "data"
    data.mkdir(exist_ok=True)
    (data / "rounds.json").write_text(json.dumps(rounds_data, ensure_ascii=False, indent=1))
    columns = []  # the rounds that exist in some year, in the order winter/summer, 1., 2., 3., objavné
    for part_slug, part_name, _ in PARTS.values():
        for rslug, rname in ROUNDS.values():
            key = f"{part_slug} {rslug}"
            if any(key in y["cells"] for y in overview):
                columns.append({"key": key, "part": part_name, "round": rname})
    (data / "overview.json").write_text(json.dumps({"columns": columns, "years": overview[::-1]},
                                                   ensure_ascii=False, indent=1))
    (ROOT / "docs").mkdir(exist_ok=True)
    with open(ROOT / "docs" / "missing-hints.md", "w") as f:
        f.write("# Chýbajúce nápovedy\n\nVygenerované skriptom `tools/build_site.py`, neupravujte ručne. "
                "Nápovedy sú v súbore `hints.yaml` v priečinku kola (importované zo stránky súťaže "
                "skriptom `tools/import_hints.py`). Spoločné malé nápovedy objavných kôl sú v `small-hint.md` "
                "v priečinku kola.\n\n")
        for name, path, missing, no_picture in missing_hints:
            what = [m.lower() + " chýba" for m in missing] + [t.lower() + " – chýba obrázok" for t in no_picture]
            f.write(f"- {name} (`{path}`): {', '.join(what)}\n")
    log(f"Done in {time.time() - start:.0f} s: {sum(len(r['problems']) for r in rounds_data)} problems, "
        f"{len(rounds_data)} rounds, {len(missing_hints)} with missing hints, "
        f"{sum(len(y['issues']) for y in overview)} with other issues, {len(authors_all)} authors")


def build_results(rounds_data):
    out = CONTENT / "vysledky"
    out.mkdir()
    out.joinpath("_index.md").write_text(fm({"title": "Výsledky", "layout": "results-list"}))
    for i, r in enumerate(rounds_data):
        if not r["results"]:
            continue
        key = Path(r["pdfProblems"]).name[:-6]
        rows = list(csv.DictReader(open(ROOT / "results" / f"{key}.csv")))
        body = ['<table class="results"><thead><tr><th>#</th><th>Meno</th><th>Ročník</th><th>Škola</th>'
                '<th>Pred</th><th>Šifry</th><th>Kolo</th><th>Spolu</th></tr></thead><tbody>']
        rank, prev = 0, None
        for n, row in enumerate(rows, 1):
            if row["points_after"] != prev:
                rank, prev = n, row["points_after"]
            pts = "".join(f"<td>{html.escape(p)}</td>" for p in [row["points"].replace("+", " ")])
            body.append(f"<tr><td>{rank}.</td><td>{html.escape(row['name'])}</td>"
                        f"<td>{html.escape(row['school_year'])}</td><td>{html.escape(row['school'])}</td>"
                        f"<td>{row['points_before']}</td>{pts}<td>{row['points_sum']}</td>"
                        f"<td><b>{row['points_after']}</b></td></tr>")
        body.append("</tbody></table>")
        slug = r["results"].split("/")[1]
        d = out / slug
        d.mkdir()
        (d / "index.html").write_text(fm({
            "title": f"Výsledky {r['year']} – {r['title']}", "weight": i + 1, "round": r,
            "csv": f"vysledky-csv/{key}.csv"}) + "\n".join(body) + "\n")


def build_files():
    out = CONTENT / "subory"
    out.mkdir()
    files = []
    for f in sorted((ROOT / "files").iterdir()):
        if f.is_dir():
            continue
        if f.suffix == ".md":
            text = f.read_text()
            title = re.search(r"^#\s+(.*)$", text, re.M)
            meta = yaml.safe_load(text.split("---", 2)[1]) if text.startswith("---") else {}
            body = text.split("---", 2)[2] if text.startswith("---") else text
            d = out / f.stem
            d.mkdir()
            title = meta.get("title") or (title[1] if title else f.stem)
            (d / "index.html").write_text(fm({"title": title, "layout": "text"}) + pandoc(body, "t-"))
            files.append({"name": title, "url": f"subory/{f.stem}/", "page": True,
                          "description": meta.get("description", "")})
        else:
            files.append({"name": f.name, "url": f"subory/{f.name}", "page": False,
                          "size": f.stat().st_size, "description": FILE_DESCRIPTIONS.get(f.name, "")})
    # organizers and photo albums: the sections of README.md
    readme = (ROOT / "README.md").read_text()
    extra = [m[0] for m in re.finditer(r"^## Odkazy na fotoalbumy.*?(?=^## |\Z)", readme, re.M | re.S)]
    # the organizers are shown on the home page
    org = re.search(r"^## Organizátori.*?\n(.*?)(?=^## |\Z)", readme, re.M | re.S)
    (SITE / "data").mkdir(exist_ok=True)
    use = re.search(r"^## Použitie.*?\n(.*?)(?=^## |\Z)", readme, re.M | re.S)
    (SITE / "data" / "readme.json").write_text(json.dumps(
        {"organizers": pandoc(org[1] if org else "", "org-"),
         "license": pandoc(use[1] if use else "", "lic-")}, ensure_ascii=False))
    # rules first, then the cipher aid, then the rest
    files.sort(key=lambda f: (not f["page"], f["name"] != "pomocka.pdf", f["name"]))
    out.joinpath("_index.md").write_text(fm({"title": "Súbory a ďalšie", "layout": "files", "files": files})
                                         + pandoc("\n".join(extra), "o-"))


if __name__ == "__main__":
    build()
