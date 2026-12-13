# Verejný archív SuŠi

Úložisko materiálov z predošlých ročníkov SuŠi. Obsahuje zdrojové kódy a PDF zadaní a vzorákov, staré výsledky a ďalšie materiály (a scripty, ktorými boli získané z pôvodných stránok a repozitárov).
Archív je zverejnený ako webová stránka na [https://susi-org.github.io](https://susi-org.github.io).

Aktuálne súťaže, ktoré organizuje SuŠi, nájdete na [https://susi.sk](https://susi.sk). 

## Obsah úložiska

- `<ročník>/<časť>/<kolo>/<NN-Názov>/` – jedna šifra: `problem.md` (zadanie), `solution.md` (vzorák, prvý riadok `Autor:`/`Autori:`), `meta.yaml` (názov, kategórie, body) a obrázky. `meta.yaml` kola obsahuje termín a tému objavného kola.
  Nápovedy sú v `hints.yaml` v priečinku kola (kľúč je číslo šifry, `small`/`big` sú malá/veľká nápoveda v markdowne, obrázky sú v priečinku šifry). Sú importované z databázy stránky súťaže skriptom `tools/import_hints.py` (vstup: export tabuľky `contests_task` v `hint-dump.sql`, ktorý nie je v gite). Malá nápoveda objavných kôl 2021/22 – 2023/24 bola spoločná pre celé kolo (text o téme); je v `small-hint.md` v priečinku kola a v `hints.yaml` ju označuje `common: true`.
  Obrázky `*-pdf.svg` sú vystrihnuté z pôvodných PDF (`tools/extract_figure.py`), lebo pôvodné SVG používajú písma, ktoré prehliadače nemajú (Minion Pro, …). Ostatné SVG majú náhradné písma dostupné všade (`tools/fix_svg_fonts.py`, napr. Minion Pro → Times New Roman, Calibri → Arial); po pridaní nového SVG ho treba spustiť aj naň.
  Známe problémy šifry alebo kola (chýbajúci obrázok, nefunkčná stránka, …) sa zapisujú do jej `meta.yaml` ako zoznam `issues:`; zobrazia sa na stránke šifry a v prehľade na úvodnej stránke. Chýbajúce riešenia, nápovedy a autorov skript nájde sám.
- `problems/`, `solutions/` – PDF zadaní a riešení celých kôl zo stránky súťaže. Niekoľko chybných (chýbajúce obrázky alebo text) je znovu vysádzaných z markdownu (`tools/build_round_pdf.py`).
- `results/` – výsledkové listiny kôl (CSV).
- `files/` – pravidlá, šifrovacia pomôcka, logá, písma.
- `docs/missing-hints.md` – zoznam chýbajúcich nápovied (generovaný).

## Webová stránka

Stránku generuje `tools/build_site.py` (markdown → HTML cez pandoc) do `site/content/`, potom ju zostaví [Hugo](https://gohugo.io/) a vyhľadávanie pripraví [Pagefind](https://pagefind.app/). Pri každom pushi do `master` to urobí GitHub Actions (`.github/workflows/deploy.yml`) a výsledok zverejní na GitHub Pages; PDF sa pri tom nevytvárajú.

### Lokálny náhľad cez Docker

Stačí Docker (alebo Podman) – všetky nástroje sú v obraze:

```sh
docker compose up                      # vygeneruje stránku a spustí ju na http://localhost:8080
PORT=8081 docker compose up            # ak je port 8080 obsadený
docker compose run --rm preview make rebuild   # vynúti úplné prebudovanie
docker compose --profile dev up dev    # živý náhľad pri úpravách šablón a CSS: http://localhost:1313 (bez vyhľadávania)
docker compose run --rm content        # len tools/build_site.py (ročníky → site/content)
```

Prvé spustenie zostaví obraz (Debian + pandoc, Hugo, Pagefind, asi 300 MB, niekoľko minút). `docker compose up`
spúšťa `make preview`, ktorý je inkrementálny: obsah sa generuje znova len pri zmene v priečinkoch ročníkov,
`files/`, `results/` alebo `tools/`, stránka a vyhľadávanie len pri zmene čohokoľvek, z čoho sa skladajú
(odtlačky v `.cache/stamps/`). Bez zmien sa hneď spustí server. Úložisko je do kontajnera pripojené, takže
vygenerované súbory (`site/content`, `site/public`, …) sú v pracovnej kópii a patria vášmu používateľovi.
Funguje na Linuxe (amd64 aj arm64, s `:z` pre SELinux), macOS aj vo WSL 2 (úložisko majte v linuxovom
súborovom systéme, nie v `/mnt/c`).

### Bez Dockeru

Potrebné: Python 3 s PyYAML, pandoc ≥ 3.1, Hugo (extended) ≥ 0.170, Pagefind ≥ 1.6. Potom `make preview`
(rovnaký inkrementálny postup), prípadne ručne:

```sh
python3 tools/build_site.py
hugo --source site                    # → site/public
pagefind --site site/public
python3 -m http.server --directory site/public 8080
```

Ručne písané stránky sú v `site/pages/`, šablóny v `site/layouts/`, štýly v `site/assets/css/main.css` (vzhľad podľa starej stránky susi.trojsten.sk, písmo Source Sans 3 v `site/static/fonts/`).

## Pôvodné skripty

`migrate.sh`, `deparse.py` a `download-results.py` vytvorili archív z pôvodných repozitárov a stránky. **`migrate.sh` znovu nespúšťajte** – zmaže priečinky ročníkov aj s neskoršími opravami. `deparse.py` sa dá použiť na jeden súbor (`deparse.py [--pdf] problem.md`).

## Organizátori SuŠi:

Ľudia, ktorí prispeli tvorbou šifier, recenzovaním, vymýšlaním nápadov, testovaním, pomocou s technickým zabezpečením, vedúcovaním sústredení...
Zoznam určite nie je kompletný.

- Viktor Balan
- Jozef Bachniček
- Peter Beňo
- Stanislav Bezák
- Michal Farnbauer
- Lukáš Gáborík
- Martina Gaňová
- Adam Gramblička
- Matea Haverlík
- Marianna Hronská
- Timea Jakubócyová
- Adriana Janáčková
- Gwen Lago
- Dušan Kavický
- Miloš Mičík
- Ivona Mikljanová
- Michal Molnár
- Matej "Krtko" Novota
- Peter "Bubu" Onduš
- Michal "Pajty" Pajtáš
- Veronika Plachá
- Ján "Janči" Plachý
- Viktória Pravdová
- Kristína Prešinská
- Tereza Prokopová
- Jozef Rajník
- Marek Sádovský
- Jakub "Skaloš" Skaloš
- Lenka Stahlová
- Michal Staník
- Martin "Štepi" Štepánek
- Daniel Teplan
- Roman Žitňanský

## Odkazy na fotoalbumy zo sústredení

- [Letné Sústredenie, Júl 2021, Výtoky](https://photos.app.goo.gl/JDtcjyUdBN2EVrjX6)
- [Zimné Sústredenie, Apríl 2022, Súľov](https://photos.app.goo.gl/6Y9GQ5wrMeZ1YguA9)
- [Letné Sústredenie, Júl 2022, Tatranská Lomnica](https://photos.app.goo.gl/uLTHYjnp5ZyHaQCx5)
- [Zimné Sústredenie, Január 2023, Zliechov](https://photos.app.goo.gl/2MJYytAwLPMQ3syDA)
- [Letné Sústredenie, Júl 2023, Vyšná Slaná](https://photos.app.goo.gl/wKTiy3gmTqb4devn8)
- [Zimné Sústredenie, Február 2024, Mníchovský potok](https://photos.app.goo.gl/CZbKLMEm3mVH5w9u6)
- [Letné Sústredenie, Jún 2024, Kokava nad Rimavicou](https://photos.app.goo.gl/73NkDF8D5Gxy9r2P6)
- [Zimné Sústredenie, Február 2025, Píla](https://photos.app.goo.gl/nMzhHogdfBW16Fa48)
- [Letné Sústredenie, TODO]()

## Použitie

Šifry sú dostupné pod licenciou [CC-BY-NC 4.0](https://en.wikipedia.org/wiki/Creative_Commons_NonCommercial_license), ale môžu obsahovať obrázky stiahnuté z internetu, ktoré takto dostupné nie sú.

## README

Pozor, sekcie s organizátormi a fotoalbumami sú generované z tohto README, nemažte ich odtiaľto.
