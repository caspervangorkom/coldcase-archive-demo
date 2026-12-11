#!/usr/bin/env python3
"""Build the Alle Cold Cases page from alle-coldcasezaken.json.

The JSON file is the sole source for dossier data, categories and statuses.
Usage: python scripts/build_demo.py alle-coldcasezaken.json index.html
"""
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_HOSTS = {"coldcasezaken.nl", "www.coldcasezaken.nl"}


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def category_css_class(category):
    return {
        "Moord": "moord",
        "Vermissing": "vermissing",
        "Onbekende doden": "onbekend",
        "Prostitutiemoorden": "moord",
        "Overige": "overige",
    }.get(category, "overige")


def status_badges(case):
    labels = {
        "opgelost": ("solved", "OPGELOST"),
        "gesloten": ("closed", "ZAAK GESLOTEN"),
        "update": ("update", "UPDATE"),
        "nieuw": ("new", "NIEUW"),
    }
    status = str(case.get("status") or "").strip().lower()
    if status not in labels:
        return ""
    css_class, label = labels[status]
    return f'<div class="status-stack"><span class="status-badge {css_class}">{label}</span></div>'


def load_cases(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise ValueError("alle-coldcasezaken.json moet een object met een cases-array bevatten")

    cases, seen_ids = [], set()
    for number, item in enumerate(data["cases"], 1):
        if not isinstance(item, dict):
            raise ValueError(f"Record {number} is geen object")
        if item.get("active") is False:
            continue
        case_id = str(item.get("id") or "").strip()
        name = str(item.get("name") or "").strip()
        url = str(item.get("url") or "").strip()
        if not case_id:
            raise ValueError(f"Record {number} heeft geen id")
        if case_id in seen_ids:
            raise ValueError(f"Dubbel dossier-id: {case_id}")
        if not name:
            raise ValueError(f"Dossier {case_id} heeft geen naam")
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or parsed.hostname not in ALLOWED_HOSTS:
            raise ValueError(f"Ongeldige dossierlink voor {case_id}: {url!r}")
        category = str(item.get("category") or "Overige").strip()
        if category not in {"Moord", "Vermissing", "Onbekende doden", "Prostitutiemoorden", "Overige"}:
            raise ValueError(f"Onbekende categorie voor {case_id}: {category!r}")
        year = item.get("year")
        if year in ("", None):
            year = None
        elif not isinstance(year, (int, float)):
            raise ValueError(f"Ongeldig jaartal voor {case_id}: {year!r}")
        themes = item.get("themes") or []
        if not isinstance(themes, list) or not all(isinstance(theme, str) for theme in themes):
            raise ValueError(f"Ongeldige thematische labels voor {case_id}: {themes!r}")
        cases.append({
            "id": case_id,
            "name": name,
            "place": str(item.get("place") or "").strip(),
            "year": year,
            "category": category,
            "themes": themes,
            "image": str(item.get("image") or "").strip(),
            "url": url,
            "status": str(item.get("status") or "").strip().lower(),
        })
        seen_ids.add(case_id)
    if not cases:
        raise ValueError("Geen actieve dossiers gevonden")
    return cases


def make_cards(cases):
    cards = []
    for case in cases:
        badges = status_badges(case)
        if case["image"]:
            photo = (
                f'<div class="photo"><img loading="lazy" decoding="async" '
                f'src="{esc(case["image"])}" alt="Dossierfoto bij {esc(case["name"])}">'
                f'{badges}</div>'
            )
        else:
            placeholder = (
                '<div class="photo-placeholder" style="position:absolute;inset:0;display:flex;'
                'align-items:center;justify-content:center;padding:18px;color:#68778a;'
                'text-align:center;font-size:13px;background:#EEF1F4">Foto niet beschikbaar</div>'
            )
            photo = f'<div class="photo">{placeholder}{badges}</div>'
        year = f' · {esc(case["year"])}' if case["year"] is not None else ""
        cta = "Geef een tip" if case["url"].rstrip("/") == "https://www.coldcasezaken.nl/zaak-zonder-dossier" else "Bekijk dossier"
        cards.append(
            f'<a class="card" href="{esc(case["url"])}">{photo}<div class="card-body">'
            f'<div class="badge-row"><span class="badge {category_css_class(case["category"])}">{esc(case["category"])}</span></div>'
            f'<h3>{esc(case["name"])}</h3><p class="meta">{esc(case["place"])}{year}</p>'
            f'<div class="card-bottom"><span class="cta">{cta} <span class="arrow" aria-hidden="true">»</span></span></div>'
            f'</div></a>'
        )
    return "\n".join(cards)


def update_index(source, cases):
    data_json = json.dumps(cases, ensure_ascii=False, separators=(",", ":"))
    source, count = re.subn(
        r"const cases=\[.*?\];",
        lambda _m: "const cases=" + data_json + ";",
        source, count=1, flags=re.S,
    )
    if count != 1:
        raise SystemExit("Bestaande const cases-declaratie niet gevonden")

    grid_pattern = r'<div class="grid" id="cc-grid">.*?(?=\n</div>\n</div>\n<script>)'
    source, count = re.subn(
        grid_pattern,
        lambda _m: '<div class="grid" id="cc-grid">\n' + make_cards(cases),
        source, count=1, flags=re.S,
    )
    if count != 1:
        raise SystemExit("Bestaande dossier-grid niet gevonden")

    source, count = re.subn(
        r'<strong id="cc-count">.*?</strong>',
        f'<strong id="cc-count">{len(cases)} dossiers</strong>', source, count=1,
    )
    if count != 1:
        raise SystemExit("Dossierteller niet gevonden")

    # Prostitutiemoorden is a regular fifth category, not a thematic filter.
    if '<option>Prostitutiemoorden</option>' not in source and '<option value="Prostitutiemoorden">Prostitutiemoorden</option>' not in source:
        source, count = re.subn(
            r'(<option>Onbekende doden</option>)(\s*)(<option>Overige</option>)',
            r'\1\2<option>Prostitutiemoorden</option>\2\3',
            source, count=1,
        )
        if count != 1:
            raise SystemExit("Categorie-dropdown niet gevonden")
    # Keep every category-driven part of the existing page in sync.
    source = source.replace(
        'const catClass=value=>value==="Moord"?"moord":value==="Vermissing"?"vermissing":value==="Onbekende doden"?"onbekend":"overige";',
        'const catClass=value=>value==="Moord"||value==="Prostitutiemoorden"?"moord":value==="Vermissing"?"vermissing":value==="Onbekende doden"?"onbekend":"overige";',
    )
    source = source.replace(
        'const cats=["Moord","Vermissing","Onbekende doden","Overige"];',
        'const cats=["Moord","Vermissing","Onbekende doden","Prostitutiemoorden","Overige"];',
    )
    source = source.replace(
        '"Onbekende doden":"#397c78","Overige":"#68778a"',
        '"Onbekende doden":"#397c78","Prostitutiemoorden":"#3985B8","Overige":"#68778a"',
    )
    source = source.replace(
        'category==="Prostitutiemoorden"?(c.themes||[]).includes(category):c.category===category',
        'c.category===category',
    )
    source = source.replace(
        '$("cc-type").value==="Prostitutiemoorden"?(c.themes||[]).includes("Prostitutiemoorden"):c.category===$("cc-type").value',
        'c.category===$("cc-type").value',
    )
    source = source.replace(
        'scope.style.background=category?categoryColors[category]:"#eaf0f7";',
        'scope.style.background=categoryColors[category]||"#eaf0f7";',
    )
    source = source.replace(
        'scope.style.color=category?"#fff":"#224576";',
        'scope.style.color=categoryColors[category]?"#fff":"#224576";',
    )
    return source


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Gebruik: build_demo.py alle-coldcasezaken.json index.html")
    cases = load_cases(sys.argv[1])
    index_path = Path(sys.argv[2])
    original = index_path.read_text(encoding="utf-8")
    updated = update_index(original, cases)
    # Pas schrijven nadat alle controles en vervangingen geslaagd zijn.
    index_path.write_text(updated, encoding="utf-8")
    print(f"Gebouwd: {len(cases)} dossiers in {index_path}")


if __name__ == "__main__":
    main()
