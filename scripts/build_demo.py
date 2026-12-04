#!/usr/bin/env python3
"""Build the Coldcasezaken demo from canonical cases.json.

Demo-only status labels are added here. The canonical cases.json is never changed.
Usage: python scripts/build_demo.py cases.json index.html
"""
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

DEMO_STATUSES = {
    "tania-van-kerkhoven": "opgelost",
    "jakob-johan-de-bruijn": "gesloten",
    "sjef-leukel": "update",
    "pablo-hermeler": "update",
    "duncan-zwakke": "update",
    "antoinette-bont-1995-geen-sitedossier": "update",
    "louis-van-dam-demo": "update",
    "yoran-krol": "gesloten",
}

DEMO_EXTRA_CASES = [{
    "name": "De moord op Louis 'Loek' van Dam 1992",
    "place": "Den Haag",
    "year": 1992,
    "category": "Moord",
    "url": "https://www.coldcasezaken.nl/louis-van-dam",
    "image": "https://primary.jwwb.nl/public/t/l/i/temp-bqjoudxtrdpcquxbogqx/1-1.png",
    "id": "louis-van-dam-demo",
    "status": "update",
}]


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def status_badges(case):
    labels = {
        "opgelost": ("solved", "OPGELOST"),
        "gesloten": ("closed", "ZAAK GESLOTEN"),
        "update": ("update", "UPDATE"),
        "nieuw": ("new", "NIEUW"),
    }
    status = case.get("status", "")
    if status not in labels:
        return ""
    css_class, label = labels[status]
    return f'<div class="status-stack"><span class="status-badge {css_class}">{label}</span></div>'


def load_cases(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("cases", raw.get("records", []))
    if not isinstance(raw, list):
        raise ValueError("cases.json must contain a JSON array")

    cases, seen_ids = [], set()
    for number, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Record {number} is not an object")
        case_id = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        link = str(item.get("link") or "").strip()
        if not case_id:
            raise ValueError(f"Record {number} has no id")
        if case_id in seen_ids:
            raise ValueError(f"Duplicate dossier id: {case_id}")
        if not title:
            raise ValueError(f"Record {case_id} has no title")
        parsed = urlparse(link)
        if parsed.scheme not in ("http", "https") or parsed.hostname not in (
            "coldcasezaken.nl", "www.coldcasezaken.nl"
        ):
            raise ValueError(f"Unexpected dossier URL for {case_id}: {link!r}")
        seen_ids.add(case_id)
        cases.append({
            "name": title,
            "place": str(item.get("geoPlace") or "").strip(),
            "year": item.get("year") if item.get("year") not in ("", None) else None,
            "category": str(item.get("category") or "Overige").strip(),
            "url": link,
            "image": str(item.get("image") or "").strip(),
            "id": case_id,
            "status": DEMO_STATUSES.get(case_id, ""),
        })
    for extra in DEMO_EXTRA_CASES:
        if extra["id"] not in seen_ids:
            cases.append(extra.copy())
            seen_ids.add(extra["id"])
    return cases


def make_cards(cases):
    cards = []
    for case in cases:
        if case["image"]:
            photo = (
                f'<div class="photo"><img loading="lazy" decoding="async" '
                f'src="{esc(case["image"])}" alt="Dossierfoto bij {esc(case["name"])}">'
                f'{status_badges(case)}</div>'
            )
        else:
            photo = f'<div class="photo" aria-hidden="true">{status_badges(case)}</div>'
        year = f' · {esc(case["year"])}' if case["year"] is not None else ""
        category_class = case["category"].lower().replace(" ", "-")
        cta = "Geef een tip" if case["url"].rstrip("/") == "https://www.coldcasezaken.nl/zaak-zonder-dossier" else "Bekijk dossier"
        cards.append(
            f'<a class="card" href="{esc(case["url"])}">{photo}<div class="card-body">'
            f'<div class="badge-row"><span class="badge {esc(category_class)}">{esc(case["category"])}</span></div>'
            f'<h3>{esc(case["name"])}</h3><p class="meta">{esc(case["place"])}{year}</p>'
            f'<div class="card-bottom"><span class="cta">{cta} <span class="arrow" aria-hidden="true">»</span></span></div>'
            f'</div></a>'
        )
    return "\n".join(cards)


def replace_once(source, old, new, description):
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one occurrence of {description}; found {count}. No index.html changes were written.")
    return source.replace(old, new, 1)


def update_index(source, cases):
    data_json = json.dumps(cases, ensure_ascii=False, separators=(",", ":"))
    source, count = re.subn(
        r"const cases=\[.*?\];", lambda _m: "const cases=" + data_json + ";",
        source, count=1, flags=re.S,
    )
    if count != 1:
        raise SystemExit("Could not find the existing const cases declaration")

    grid_pattern = r'<div class="grid" id="cc-grid">.*?(?=\n</div>\n</div>\n<script>)'
    source, count = re.subn(
        grid_pattern, lambda _m: '<div class="grid" id="cc-grid">\n' + make_cards(cases),
        source, count=1, flags=re.S,
    )
    if count != 1:
        raise SystemExit("Could not find the existing dossier grid")

    source, count = re.subn(
        r'<strong id="cc-count">.*?</strong>',
        f'<strong id="cc-count">{len(cases)} dossiers</strong>', source, count=1,
    )
    if count != 1:
        raise SystemExit("Could not update the dossier count")

    old_css = """#cc-archive-demo .status-badge.solved{background:#D71920}
#cc-archive-demo .status-badge.closed{background:#E07824}
#cc-archive-demo .status-badge.update{background:#168C83}
#cc-archive-demo .status-badge.new{background:#315FB5}"""
    new_css = """#cc-archive-demo .status-badge.solved{background:#17365D}
#cc-archive-demo .status-badge.closed{background:#E07824}
#cc-archive-demo .status-badge.update{background:#9C5B00}
#cc-archive-demo .status-badge.new{background:#6741A5}"""
    source = replace_once(source, old_css, new_css, "the existing status badge colors")

    source = source.replace(
        'const rows=cases.filter(c=>Number(c.year)<=2026&&(!category||c.category===category));',
        'const rows=cases.filter(c=>c.year!==null&&c.year!==""&&Number.isFinite(Number(c.year))&&Number(c.year)<=2026&&(!category||c.category===category));',
    )
    return source


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_demo.py cases.json index.html")
    cases = load_cases(sys.argv[1])
    index_path = Path(sys.argv[2])
    original = index_path.read_text(encoding="utf-8")
    updated = update_index(original, cases)
    # Write only after every expected replacement has succeeded.
    index_path.write_text(updated, encoding="utf-8")
    print(f"Built {len(cases)} dossiers into {index_path}")


if __name__ == "__main__":
    main()
