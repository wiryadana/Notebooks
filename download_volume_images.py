#!/usr/bin/env python3
"""
Pure Python 3 downloader for verified open-licensed (CC0 / CC-BY / CC-BY-SA / PD)
raster medical figures (PNG/JPG) into images/volume/.

Fixes over v1:
  - Strictly requires original MIME in {image/jpeg, image/png, image/svg+xml}
    (completely blocks .pdf, .ogv, .webm, .djvu thumbnails).
  - Multi-stage Wikimedia Commons search with keyword relevance & blocklist filtering.
  - Built-in CC BY 4.0 fallback from The Ultrasound Journal (Koratala 2024, Decoding VExUS)
    for clinical IVC ultrasound if needed.

Usage on Windows cmd.exe:
    python download_volume_images.py
"""

from __future__ import annotations

import json
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

OUT_DIR = Path("images") / "volume"
API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = (
    "WiryadanaNotebookQuartoBot/2.0 "
    "(Educational medical textbook; https://github.com/wiryadana)"
)

ALLOWED_ORIG_MIMES = {
    "image/jpeg",
    "image/png",
    "image/svg+xml",
}

BLOCKED_EXTENSIONS = (
    ".pdf",
    ".djvu",
    ".ogv",
    ".webm",
    ".ogg",
    ".mp4",
    ".mov",
    ".avi",
    ".tif",
    ".tiff",
    ".gif",
    ".webp",
)

BLOCKED_KEYWORDS = (
    "annual report",
    "proceedings",
    "portrait",
    "building",
    "hospital",
    "logo",
    "coat of arms",
    "stamp",
    "book cover",
    "title page",
    "newspaper",
)

ALLOWED_LICENSE_TOKENS = (
    "cc0",
    "cc by",
    "cc-by",
    "public domain",
    "pd",
)

TARGETS = [
    {
        "stem": "fluid_compartments",
        "qmd_expected": "fluid_compartments.png",
        "preferred_titles": [
            "File:2702 Fluid Compartments.jpg",
            "File:2601 Fluid Compartments.jpg",
            "File:Cellular fluid content.svg",
            "File:Body fluid compartments.svg",
            "File:Body water distribution.svg",
        ],
        "search_queries": [
            "2702 Fluid Compartments",
            "intracellular extracellular fluid compartments",
            "intracellular fluid interstitial plasma",
            "body water intracellular extracellular",
        ],
        "must_match_any": ("fluid", "water", "compartment", "intracellular", "extracellular", "plasma"),
        "width": 1200,
    },
    {
        "stem": "frank_starling_curve",
        "qmd_expected": "frank_starling_curve.png",
        "preferred_titles": [
            "File:Frank-Starling law.svg",
            "File:Starling law.svg",
            "File:Frank-Starling mechanism.svg",
            "File:Frank-Starling curve.svg",
            "File:Starling-curve.svg",
            "File:2026 Frank-Starling Mechanism.jpg",
            "File:Cardiac output curve.svg",
        ],
        "search_queries": [
            "Frank-Starling",
            "Frank Starling curve",
            "Starling law heart",
            "venous return Guyton",
        ],
        "must_match_any": ("starling", "preload", "stroke volume", "cardiac output", "guyton", "venous return"),
        "width": 1200,
    },
    {
        "stem": "ivc_ultrasound",
        "qmd_expected": "ivc_ultrasound.jpg",
        "preferred_titles": [
            "File:IVC ultrasound.jpg",
            "File:Inferior vena cava ultrasound.jpg",
            "File:Ultrasound of the inferior vena cava.jpg",
            "File:Normal IVC ultrasound.jpg",
            "File:IVC long axis ultrasound.png",
        ],
        "search_queries": [
            "inferior vena cava ultrasound",
            "inferior vena cava sonography",
            "IVC ultrasound",
            "vena cava echocardiography",
        ],
        "must_match_any": ("ivc", "vena cava", "cava", "subcostal", "ultrasound", "sonography", "echocardiography"),
        "springer_fallback": {
            "article_url": "https://theultrasoundjournal.springeropen.com/articles/10.1186/s13089-024-00396-z",
            "fig_keywords": ("IVC", "inferior vena cava", "hepatic vein", "Fig5", "Fig4"),
            "attribution": "Koratala et al. (2024), Decoding VExUS, The Ultrasound Journal (doi:10.1186/s13089-024-00396-z)",
            "license": "CC BY 4.0",
        },
        "width": 1200,
    },
    {
        "stem": "lung_b_lines_edema",
        "qmd_expected": "lung_b_lines_edema.jpg",
        "preferred_titles": [
            "File:B-lines lung ultrasound.jpg",
            "File:Lung ultrasound B-lines.png",
            "File:Pulmonary edema lung ultrasound.jpg",
            "File:B-lines.jpg",
            "File:B lines ultrasound.png",
            "File:Lung rockets.jpg",
        ],
        "search_queries": [
            "B-lines ultrasound",
            "lung ultrasound pulmonary edema",
            "B lines lung ultrasound",
            "lung ultrasound interstitial",
        ],
        "must_match_any": ("b-line", "b line", "lung ultrasound", "pulmonary edema", "pleural", "comet", "sonography"),
        "springer_fallback": {
            "article_url": "https://theultrasoundjournal.springeropen.com/articles/10.1186/s13089-020-00163-w",
            "fig_keywords": ("B-line", "lung", "VExUS", "Fig1", "Fig2"),
            "attribution": "Beaubien-Souligny et al. (2020), The Ultrasound Journal (doi:10.1186/s13089-020-00163-w)",
            "license": "CC BY 4.0",
        },
        "width": 1200,
    },
]


def http_get(url: str, timeout: int = 35) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
        return resp.read()


def http_get_json(params: dict) -> dict:
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    return json.loads(http_get(url, timeout=30).decode("utf-8"))


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").replace("\n", " ").strip()


def is_open_license(license_name: str) -> bool:
    low = (license_name or "").lower()
    if any(bad in low for bad in ("nc", "nd", "fair use", "copyrighted", "gfdl-only")):
        return False
    return any(tok in low for tok in ALLOWED_LICENSE_TOKENS)


def detect_raster_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def query_file_info(titles: list[str], width: int) -> list[dict]:
    if not titles:
        return []
    params = {
        "action": "query",
        "format": "json",
        "titles": "|".join(titles[:20]),
        "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
        "iiurlwidth": str(width),
    }
    data = http_get_json(params)
    pages = data.get("query", {}).get("pages", {})
    results = []
    for page in pages.values():
        if "missing" in page or "imageinfo" not in page:
            continue
        title = page.get("title", "")
        title_low = title.lower()
        if any(title_low.endswith(ext) for ext in BLOCKED_EXTENSIONS):
            continue

        info = page["imageinfo"][0]
        orig_mime = (info.get("mime") or "").lower()
        if orig_mime not in ALLOWED_ORIG_MIMES:
            continue

        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if orig_mime != "image/svg+xml" and (w < 300 or h < 180):
            continue

        meta = info.get("extmetadata", {})
        license_short = strip_html(meta.get("LicenseShortName", {}).get("value", ""))
        if not is_open_license(license_short):
            continue

        desc = strip_html(meta.get("ImageDescription", {}).get("value", ""))
        cats = strip_html(meta.get("Categories", {}).get("value", ""))
        combined_text = f"{title} {desc} {cats}".lower()
        if any(bad in combined_text for bad in BLOCKED_KEYWORDS):
            continue

        artist = strip_html(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons contributor"
        download_url = info.get("thumburl") or info.get("url")
        if not download_url:
            continue

        results.append(
            {
                "title": title,
                "url": download_url,
                "description_url": info.get("descriptionurl", ""),
                "orig_mime": orig_mime,
                "license": license_short,
                "artist": artist,
                "desc": desc[:140],
                "combined_text": combined_text,
            }
        )
    return results


def search_commons_files(query: str, limit: int = 12) -> list[str]:
    params = {
        "action": "query",
        "format": "json",
        "list": "search",
        "srnamespace": "6",  # File: namespace
        "srsearch": query,
        "srlimit": str(limit),
    }
    data = http_get_json(params)
    titles = []
    for hit in data.get("query", {}).get("search", []):
        t = hit.get("title", "")
        if not any(t.lower().endswith(ext) for ext in BLOCKED_EXTENSIONS):
            titles.append(t)
    return titles


def score_candidate(cand: dict, must_match_any: tuple[str, ...]) -> int:
    text = cand["combined_text"]
    title_low = cand["title"].lower()
    score = 0
    for kw in must_match_any:
        if kw in title_low:
            score += 4
        elif kw in text:
            score += 2
    if cand["orig_mime"] in ("image/svg+xml", "image/png"):
        score += 1
    return score


def try_springer_open_fallback(target: dict) -> Optional[dict]:
    fb = target.get("springer_fallback")
    if not fb:
        return None
    try:
        html = http_get(fb["article_url"], timeout=35).decode("utf-8", errors="ignore")
    except Exception:
        return None

    # Find full-resolution SpringerOpen figure URLs (CC BY 4.0)
    urls = re.findall(
        r'https://media\.springernature\.com/(?:full|lw685)/springer-static/image/[^"\'\s<>]+?\.(?:png|jpg|jpeg)',
        html,
        flags=re.IGNORECASE,
    )
    if not urls:
        return None

    # Prefer full resolution and matching figure keywords (e.g., Fig5, Fig4)
    seen = []
    for u in urls:
        u_full = u.replace("/lw685/", "/full/")
        if u_full not in seen:
            seen.append(u_full)

    ranked = sorted(
        seen,
        key=lambda u: sum(1 for k in fb["fig_keywords"] if k.lower() in u.lower()),
        reverse=True,
    )

    for img_url in ranked[:5]:
        try:
            raw = http_get(img_url, timeout=40)
        except Exception:
            continue
        ext = detect_raster_ext(raw)
        if not ext or len(raw) < 15_000:
            continue
        out_path = OUT_DIR / f"{target['stem']}{ext}"
        out_path.write_bytes(raw)
        return {
            "saved_as": out_path.name,
            "qmd_expected": target["qmd_expected"],
            "title": img_url.split("/")[-1],
            "artist": fb["attribution"],
            "license": fb["license"],
            "source_url": fb["article_url"],
        }
    return None


def cleanup_old_variants(stem: str) -> None:
    for ext in (".png", ".jpg", ".jpeg"):
        p = OUT_DIR / f"{stem}{ext}"
        if p.exists():
            p.unlink()


def fetch_target(target: dict) -> Optional[dict]:
    width = target["width"]
    must_match = target["must_match_any"]

    # 1. Try curated Wikimedia Commons titles first
    candidates = query_file_info(target["preferred_titles"], width)

    # 2. If none found, run progressive Wikimedia Commons searches
    if not candidates:
        collected_titles: list[str] = []
        for q in target["search_queries"]:
            for t in search_commons_files(q, limit=12):
                if t not in collected_titles:
                    collected_titles.append(t)
            time.sleep(0.3)
            if len(collected_titles) >= 18:
                break
        if collected_titles:
            raw_cands = query_file_info(collected_titles, width)
            # Keep only candidates matching at least one domain keyword
            candidates = [c for c in raw_cands if score_candidate(c, must_match) >= 2]
            candidates.sort(key=lambda c: score_candidate(c, must_match), reverse=True)

    # 3. Download highest-scoring verified Wikimedia image
    for cand in candidates:
        try:
            raw = http_get(cand["url"], timeout=45)
        except Exception:
            continue
        actual_ext = detect_raster_ext(raw)
        if not actual_ext or len(raw) < 10_000:
            continue

        cleanup_old_variants(target["stem"])
        out_path = OUT_DIR / f"{target['stem']}{actual_ext}"
        out_path.write_bytes(raw)
        return {
            "saved_as": out_path.name,
            "qmd_expected": target["qmd_expected"],
            "title": cand["title"],
            "artist": cand["artist"],
            "license": cand["license"],
            "source_url": cand["description_url"] or cand["url"],
        }

    # 4. Optional CC BY 4.0 SpringerOpen clinical ultrasound fallback
    cleanup_old_variants(target["stem"])
    return try_springer_open_fallback(target)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    attributions: list[dict] = []
    missing: list[str] = []
    ext_changes: list[tuple[str, str]] = []

    print(f"Downloading verified open-licensed raster figures to:\n  {OUT_DIR.resolve()}\n")

    for target in TARGETS:
        print(f"-> Fetching {target['qmd_expected']} ...")
        meta = fetch_target(target)
        if meta:
            print(f"   [OK] {meta['saved_as']} <- {meta['title']} ({meta['license']})")
            print(f"        Source: {meta['source_url']}")
            attributions.append(meta)
            if meta["saved_as"] != meta["qmd_expected"]:
                ext_changes.append((meta["qmd_expected"], meta["saved_as"]))
        else:
            print(f"   [MISS] No verified open-licensed image found for {target['qmd_expected']}")
            missing.append(target["qmd_expected"])
        time.sleep(0.4)

    manifest = OUT_DIR / "ATTRIBUTION.md"
    lines = [
        "# Image Attribution & License Manifest (`images/volume/`)",
        "",
        "| Local File | Source Title | Author / Attribution | License | Source URL |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for item in attributions:
        lines.append(
            f"| `{item['saved_as']}` | {item['title']} | {item['artist']} | "
            f"{item['license']} | {item['source_url']} |"
        )
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\nAttribution manifest updated: {manifest}")

    if ext_changes:
        print("\n[ACTION NEEDED] Update image extension(s) in your .qmd file for pdfLaTeX safety:")
        for old_name, new_name in ext_changes:
            print(f"  Replace: images/volume/{old_name}  -->  images/volume/{new_name}")

    if missing:
        print("\nMissing targets:", ", ".join(missing))
        return 1

    print("\nAll 4 figures downloaded cleanly. Please visually inspect images/volume/ before quarto render.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
