#!/usr/bin/env python3
import html, json, re, sys
from pathlib import Path

def esc(v):
    return html.escape("" if v is None else str(v), quote=True)

def load_cases(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("cases", raw.get("records", []))
    if not isinstance(raw, list):
        raise ValueError("cases.json must contain an array")
    out, seen = [], set()
    for i, item in enumerate(raw, 1):
        cid = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        link = str(item.get("link") or "").strip()
        if not cid or cid in seen:
            raise ValueError(f"Missing or duplicate id at record {i}: {cid}")
        if not title:
            raise ValueError(f"Missing title for {cid}")
        if not re.match(r"^https://www\.coldcasezaken\.nl/", link):
            raise ValueError(f"Unexpected dossier URL for {cid}: {link!r}")
        seen.add(cid)
        out.append({
            "name": title, "place": str(item.get("geoPlace") or "").strip(),
            "year": item.get("year") if item.get("year") not in ("", None) else None,
            "category": str(item.get("category") or "Overige").strip(),
            "url": link, "image": str(item.get("image") or "").strip(), "id": cid
        })
    return out

def cards(cases):
    result = []
    for c in cases:
        photo = (f'<div class="photo"><img loading="lazy" decoding="async" src="{esc(c["image"])}" alt="Dossierfoto bij {esc(c["name"])}"></div>'
                 if c["image"] else '<div class="photo" aria-hidden="true"></div>')
        year = f' · {esc(c["year"])}' if c["year"] is not None else ""
        cat = c["category"].lower().replace(" ", "-")
        result.append(
            f'<a class="card" href="{esc(c["url"])}">{photo}<div class="card-body">'
            f'<div class="badge-row"><span class="badge {esc(cat)}">{esc(c["category"])}</span></div>'
            f'<h3>{esc(c["name"])}</h3><p class="meta">{esc(c["place"])}{year}</p>'
            f'<div class="card-bottom"><span class="cta">Bekijk dossier <span class="arrow" aria-hidden="true">»</span></span></div>'
            f'</div></a>'
        )
    return "\n".join(result)

def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_demo.py cases.json index.html")
    data = load_cases(sys.argv[1])
    path = Path(sys.argv[2])
    source = path.read_text(encoding="utf-8")
    jsdata = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    source, n = re.subn(r"const cases=\[.*?\];", "const cases=" + jsdata + ";", source, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("Could not find const cases=[...]")
    empty = '<div class="grid" id="cc-grid"></div>'
    if empty not in source:
        raise SystemExit("Could not find empty cc-grid")
    source = source.replace(empty, '<div class="grid" id="cc-grid">\n' + cards(data) + '\n</div>', 1)
    source, n = re.subn(r'<strong id="cc-count">.*?</strong>',
                        f'<strong id="cc-count">{len(data)} dossiers</strong>', source, count=1)
    if n != 1:
        raise SystemExit("Could not update dossier count")
    source = source.replace(
        '<span id="cc-result-note">40 echte dossiers · 10 per categorie</span>',
        '<span id="cc-result-note">Dossiers uit het centrale dossierbestand</span>', 1)
    source = source.replace(
        'const rows=cases.filter(c=>Number(c.year)<=2026&&(!category||c.category===category));',
        'const rows=cases.filter(c=>c.year!==null&&c.year!==""&&Number.isFinite(Number(c.year))&&Number(c.year)<=2026&&(!category||c.category===category));')
    path.write_text(source, encoding="utf-8")
    print(f"Built {len(data)} dossiers into {path}")

if __name__ == "__main__":
    main()

