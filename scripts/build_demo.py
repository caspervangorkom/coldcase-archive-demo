#!/usr/bin/env python3
"""Generate the demo's data and crawlable dossier links from the canonical cases.json.

Usage:
    python scripts/build_demo.py cases.json index.html

This script does not maintain a second dossier dataset. It replaces only the
existing JavaScript data declaration and inserts real dossier anchors into the
initial HTML. The existing CSS is left byte-for-byte unchanged.
"""
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def load_cases(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("cases", raw.get("records", []))
    if not isinstance(raw, list):
        raise ValueError("cases.json must contain a JSON array (or cases/records array)")

    cases = []
    seen_ids = set()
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

        # Validate the host and scheme, but preserve the original URL exactly.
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
            "url": link,  # Keep the source URL exactly as supplied.
            "image": str(item.get("image") or "").strip(),
            "id": case_id,
        })
    return cases


def make_cards(cases):
    cards = []
    for case in cases:
        if case["image"]:
            photo = (
                f'<div class="photo"><img loading="lazy" decoding="async" '
                f'src="{esc(case["image"])}" '
                f'alt="Dossierfoto bij {esc(case["name"])}"></div>'
            )
        else:
            photo = '<div class="photo" aria-hidden="true"><div class="photo-placeholder" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:18px;color:#68778a;text-align:center;font-size:13px;background:#EEF1F4">Geen foto</div></div>'

        year = f' · {esc(case["year"])}' if case["year"] is not None else ""
        category_class = case["category"].lower().replace(" ", "-")
        cta_label = ("Geef een tip" if case["url"].rstrip("/") ==
                     "https://www.coldcasezaken.nl/zaak-zonder-dossier"
                     else "Bekijk dossier")
        cards.append(
            f'<a class="card" href="{esc(case["url"])}">'
            f'{photo}<div class="card-body">'
            f'<div class="badge-row"><span class="badge {esc(category_class)}">'
            f'{esc(case["category"])}</span></div>'
            f'<h3>{esc(case["name"])}</h3>'
            f'<p class="meta">{esc(case["place"])}{year}</p>'
            f'<div class="card-bottom"><span class="cta">{cta_label} '
            f'<span class="arrow" aria-hidden="true">»</span></span></div>'
            f'</div></a>'
        )
    return "\n".join(cards)


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_demo.py cases.json index.html")

    cases = load_cases(sys.argv[1])
    index_path = Path(sys.argv[2])
    source = index_path.read_text(encoding="utf-8")

    # Replace only the inline JavaScript data array.
    data_json = json.dumps(cases, ensure_ascii=False, separators=(",", ":"))
    source, count = re.subn(
        r"const cases=\[.*?\];",
        lambda _match: "const cases=" + data_json + ";",
        source,
        count=1,
        flags=re.S,
    )
    if count != 1:
        raise SystemExit("Could not find the existing const cases=[...] declaration")

    # Replace the existing server-rendered cards in the initial HTML response.
    # The current index.html already contains cards, so it is not an empty grid.
    grid_pattern = r'(<div class="grid" id="cc-grid">).*?(\n</div>\n</div>\n<script>)'
    source, grid_count = re.subn(
        grid_pattern,
        lambda match: match.group(1) + "\n" + make_cards(cases) + match.group(2),
        source,
        count=1,
        flags=re.S,
    )
    if grid_count != 1:
        raise SystemExit("Could not find the existing cc-grid container and its closing tags")

    # Keep the tip wording when JavaScript redraws cards after filtering or sorting.
    source, cta_count = re.subn(
        r'<div class="card-bottom"><span class="cta">Bekijk dossier <span class="arrow"',
        '<div class="card-bottom"><span class="cta">${c.url.replace(/\\/+$/, "") === "https://www.coldcasezaken.nl/zaak-zonder-dossier" ? "Geef een tip" : "Bekijk dossier"} <span class="arrow"',
        source,
        count=1,
    )
    if cta_count != 1:
        raise SystemExit("Could not find the dynamic dossier button label")

    # Keep the no-photo placeholder when JavaScript redraws cards.
    source, photo_count = re.subn(
        r'<div class="photo"><img loading="lazy" decoding="async" src="\$\{esc\(c\.image\)\}" alt="Dossierfoto bij \$\{esc\(c\.name\)\}" onerror="recoverDossierImage\(this\)">',
        '<div class="photo">${c.image ? `<img loading="lazy" decoding="async" src="${esc(c.image)}" alt="Dossierfoto bij ${esc(c.name)}" onerror="recoverDossierImage(this)">` : `<div class="photo-placeholder" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:18px;color:#68778a;text-align:center;font-size:13px;background:#EEF1F4">Geen foto</div>`}',
        source,
        count=1,
    )
    if photo_count != 1:
        raise SystemExit("Could not find the dynamic dossier photo")

    # Use the same wording if an image URL exists but the image cannot load.
    source = source.replace(
        'placeholder.textContent="Foto niet beschikbaar";',
        'placeholder.textContent="Geen foto";',
    )

    source, count = re.subn(
        r'<strong id="cc-count">.*?</strong>',
        f'<strong id="cc-count">{len(cases)} dossiers</strong>',
        source,
        count=1,
    )
    if count != 1:
        raise SystemExit("Could not update the existing dossier count")

    source = source.replace(
        '<span id="cc-result-note">40 echte dossiers · 10 per categorie</span>',
        '<span id="cc-result-note">Dossiers uit het centrale dossierbestand</span>',
        1,
    )

    # Keep records without a year in the dossier list, but not in decade charts.
    source = source.replace(
        'const rows=cases.filter(c=>Number(c.year)<=2026&&(!category||c.category===category));',
        'const rows=cases.filter(c=>c.year!==null&&c.year!==""&&Number.isFinite(Number(c.year))&&Number(c.year)<=2026&&(!category||c.category===category));',
    )

    index_path.write_text(source, encoding="utf-8")
    print(f"Built {len(cases)} dossiers into {index_path}")


if __name__ == "__main__":
    main()
