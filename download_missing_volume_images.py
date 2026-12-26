#!/usr/bin/env python3
"""
Pure Python 3 targeted downloader for the 2 missing open-licensed figures:
  1. fluid_compartments (Wikimedia Commons: OpenStax Ch. 26 / CC BY / CC0)
  2. lung_b_lines_edema (Wikimedia Commons -> PMC9994306 CC BY 4.0 -> MDPI CC BY 4.0)

Preserves already-downloaded files in images/volume/ and updates ATTRIBUTION.md.

Usage on Windows cmd.exe:
    python3 download_missing_volume_images.py
"""

from __future__ import annotations

import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

OUT_DIR = Path("images") / "volume"
API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = (
    "WiryadanaNotebookQuartoBot/3.0 "
    "(Educational medical textbook; https://github.com/wiryadana)"
)

ALLOWED_ORIG_MIMES = {"image/jpeg", "image/png", "image/svg+xml"}
BLOCKED_EXTENSIONS = (
    ".pdf", ".djvu", ".ogv", ".webm", ".ogg",
    ".mp4", ".mov", ".avi", ".tif", ".tiff", ".gif", ".webp",
)
BLOCKED_KEYWORDS = (
    "annual report", "proceedings", "portrait", "building",
    "hospital", "logo", "coat of arms", "stamp", "book cover",
    "title page", "newspaper",
)
ALLOWED_LICENSE_TOKENS = ("cc0", "cc by", "cc-by", "public domain", "pd")


def http_get(url: str, timeout: int = 35, retries: int = 3) -> bytes:
    if url.startswith("//"):
        url = "https:" + url
    ctx = ssl.create_default_context()
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "*/*",
            },
        )
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 503):
                wait = int(e.headers.get("Retry-After", "0") or 0) or (2 * (attempt + 1))
                print(f"      [WAIT] HTTP {e.code} on {url[:70]}... retrying in {wait}s")
                time.sleep(wait)
                continue
            raise
        except Exception as e:
            last_err = e
            time.sleep(1.5)
    raise last_err if last_err else RuntimeError("Download failed")


def http_get_json(params: dict) -> dict:
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    return json.loads(http_get(url, timeout=30).decode("utf-8"))


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").replace("\n", " ").strip()


def is_open_license(license_name: str) -> bool:
    low = (license_name or "").lower()
    if any(bad in low for bad in ("by-nc", "-nc", "non-commercial", "by-nd", "-nd", "fair use", "copyrighted")):
        return False
    return any(tok in low for tok in ALLOWED_LICENSE_TOKENS)


def detect_raster_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def search_commons_files(query: str, limit: int = 15) -> list[str]:
    params = {
        "action": "query",
        "format": "json",
        "list": "search",
        "srnamespace": "6",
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


def query_file_info(titles: list[str], width: int = 1200) -> list[dict]:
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
        if any(title.lower().endswith(ext) for ext in BLOCKED_EXTENSIONS):
            continue

        info = page["imageinfo"][0]
        orig_mime = (info.get("mime") or "").lower()
        if orig_mime not in ALLOWED_ORIG_MIMES:
            continue

        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if orig_mime != "image/svg+xml" and (w < 250 or h < 150):
            continue

        meta = info.get("extmetadata", {})
        license_short = strip_html(meta.get("LicenseShortName", {}).get("value", ""))
        if not is_open_license(license_short):
            continue

        desc = strip_html(meta.get("ImageDescription", {}).get("value", ""))
        cats = strip_html(meta.get("Categories", {}).get("value", ""))
        combined = f"{title} {desc} {cats}".lower()
        if any(bad in combined for bad in BLOCKED_KEYWORDS):
            continue

        # Prefer direct original URL for PNG/JPG to avoid Wikimedia thumb 429 throttling;
        # use thumburl only for SVG (so Wikimedia rasterizes SVG -> PNG).
        if orig_mime == "image/svg+xml":
            dl_url = info.get("thumburl") or ""
        else:
            dl_url = info.get("url") or info.get("thumburl") or ""
        if not dl_url:
            continue

        artist = strip_html(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons contributor"
        results.append(
            {
                "title": title,
                "url": dl_url,
                "fallback_url": info.get("thumburl") or info.get("url") or "",
                "description_url": info.get("descriptionurl", ""),
                "orig_mime": orig_mime,
                "license": license_short,
                "artist": artist,
                "combined": combined,
            }
        )
    return results


def download_from_commons(
    stem: str,
    qmd_expected: str,
    preferred_titles: list[str],
    search_queries: list[str],
    must_match_any: tuple[str, ...],
) -> Optional[dict]:
    candidates = query_file_info(preferred_titles)
    if not candidates:
        found: list[str] = []
        for q in search_queries:
            try:
                hits = search_commons_files(q, limit=15)
            except Exception as e:
                print(f"   [WARN] Search failed for '{q}': {e}")
                continue
            for t in hits:
                if t not in found:
                    found.append(t)
            time.sleep(0.5)
            if len(found) >= 24:
                break
        if found:
            raw_cands = query_file_info(found)
            scored = []
            for c in raw_cands:
                title_low = c["title"].lower()
                s = sum(4 if kw in title_low else (2 if kw in c["combined"] else 0) for kw in must_match_any)
                if s >= 2:
                    scored.append((s, c))
            scored.sort(key=lambda x: x[0], reverse=True)
            candidates = [c for _, c in scored]

    for cand in candidates[:8]:
        print(f"   [TRY] Commons: {cand['title']} ({cand['license']})")
        for u in (cand["url"], cand["fallback_url"]):
            if not u:
                continue
            try:
                raw = http_get(u, timeout=40)
            except Exception as e:
                print(f"      [ERR] {e}")
                continue
            ext = detect_raster_ext(raw)
            if ext and len(raw) >= 8_000:
                out_path = OUT_DIR / f"{stem}{ext}"
                out_path.write_bytes(raw)
                return {
                    "saved_as": out_path.name,
                    "qmd_expected": qmd_expected,
                    "title": cand["title"],
                    "artist": cand["artist"],
                    "license": cand["license"],
                    "source_url": cand["description_url"] or u,
                }
        time.sleep(0.6)
    return None


def download_from_html_article(
    stem: str,
    qmd_expected: str,
    article_url: str,
    img_patterns: list[str],
    attribution: str,
    license_label: str,
) -> Optional[dict]:
    print(f"   [TRY] Open-Access Article ({license_label}): {article_url}")
    try:
        html = http_get(article_url, timeout=40).decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"      [ERR] Could not load article page: {e}")
        return None

    matched_urls: list[str] = []
    for pat in img_patterns:
        for m in re.findall(pat, html, flags=re.IGNORECASE):
            u = m if isinstance(m, str) else m[0]
            if u.startswith("//"):
                u = "https:" + u
            elif u.startswith("/"):
                parsed = urllib.parse.urlparse(article_url)
                u = f"{parsed.scheme}://{parsed.netloc}{u}"
            if u not in matched_urls:
                matched_urls.append(u)

    for img_url in matched_urls[:6]:
        print(f"      [TRY IMG] {img_url[:95]}")
        try:
            raw = http_get(img_url, timeout=40)
        except Exception as e:
            print(f"      [ERR] {e}")
            continue
        ext = detect_raster_ext(raw)
        if ext and len(raw) >= 12_000:
            out_path = OUT_DIR / f"{stem}{ext}"
            out_path.write_bytes(raw)
            return {
                "saved_as": out_path.name,
                "qmd_expected": qmd_expected,
                "title": img_url.split("/")[-1].split("?")[0],
                "artist": attribution,
                "license": license_label,
                "source_url": article_url,
            }
    return None


def update_attribution_manifest(new_items: list[dict]) -> None:
    manifest = OUT_DIR / "ATTRIBUTION.md"
    existing_rows: dict[str, str] = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.startswith("| `") and "` |" in line:
                fname = line.split("`")[1]
                existing_rows[fname] = line

    for item in new_items:
        existing_rows[item["saved_as"]] = (
            f"| `{item['saved_as']}` | {item['title']} | {item['artist']} | "
            f"{item['license']} | {item['source_url']} |"
        )

    lines = [
        "# Image Attribution & License Manifest (`images/volume/`)",
        "",
        "| Local File | Source Title | Author / Attribution | License | Source URL |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for fname in sorted(existing_rows):
        lines.append(existing_rows[fname])
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    added: list[dict] = []
    ext_changes: list[tuple[str, str]] = []
    still_missing: list[str] = []

    print(f"Fetching missing open-licensed figures into:\n  {OUT_DIR.resolve()}\n")

    # ------------------------------------------------------------------
    # Target 1: fluid_compartments (OpenStax Ch. 26 / Wikimedia Commons)
    # ------------------------------------------------------------------
    print("-> Target 1: fluid_compartments.png")
    res1 = download_from_commons(
        stem="fluid_compartments",
        qmd_expected="fluid_compartments.png",
        preferred_titles=[
            "File:2601 Fluid Compartments in the Human Body.jpg",
            "File:2602 Fluid Compartments.jpg",
            "File:2603 Pie Charts of Body Fluid.jpg",
            "File:Cellular fluid content.svg",
            "File:Body fluid compartments.png",
            "File:Fluid compartments.svg",
        ],
        search_queries=[
            "2601 Fluid Compartments",
            "2602 Fluid Compartments",
            "Fluid Compartments",
            "Extracellular fluid intracellular",
            "Body water compartments",
        ],
        must_match_any=("fluid", "compartment", "intracellular", "extracellular", "interstitial", "water"),
    )
    if res1:
        print(f"   [OK] {res1['saved_as']} <- {res1['title']} ({res1['license']})")
        added.append(res1)
        if res1["saved_as"] != res1["qmd_expected"]:
            ext_changes.append((res1["qmd_expected"], res1["saved_as"]))
    else:
        print("   [MISS] fluid_compartments")
        still_missing.append("fluid_compartments.png")

    time.sleep(0.8)

    # ------------------------------------------------------------------
    # Target 2: lung_b_lines_edema (Commons -> PMC9994306 -> MDPI)
    # ------------------------------------------------------------------
    print("\n-> Target 2: lung_b_lines_edema.jpg")
    res2 = download_from_commons(
        stem="lung_b_lines_edema",
        qmd_expected="lung_b_lines_edema.jpg",
        preferred_titles=[
            "File:B-lines.jpg",
            "File:B-lines.png",
            "File:Lung ultrasound B-lines.jpg",
            "File:B-lines lung ultrasound.png",
            "File:Pulmonary edema ultrasound.png",
            "File:Interstitial syndrome ultrasound.jpg",
        ],
        search_queries=[
            "B-lines",
            "lung ultrasound edema",
            "lung ultrasound pleural",
            "interstitial syndrome ultrasound",
        ],
        must_match_any=("b-line", "b line", "lung", "pulmonary", "pleural", "edema", "interstitial"),
    )

    # Fallback 2A: PMC9994306 (Kearney et al. 2022, POCUS Journal, CC BY 4.0) - Figure 3 = B-lines
    if not res2:
        res2 = download_from_html_article(
            stem="lung_b_lines_edema",
            qmd_expected="lung_b_lines_edema.jpg",
            article_url="https://pmc.ncbi.nlm.nih.gov/articles/PMC9994306/",
            img_patterns=[
                r'https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^"\'\s<>]*g003[^"\'\s<>]*\.(?:jpg|jpeg|png)',
                r'https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^"\'\s<>]*f003[^"\'\s<>]*\.(?:jpg|jpeg|png)',
                r'https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^"\'\s<>]*\.(?:jpg|jpeg|png)',
            ],
            attribution="Kearney et al. (2022), Integrative Volume Status Assessment, POCUS Journal (PMC9994306)",
            license_label="CC BY 4.0",
        )

    # Fallback 2B: MDPI Medicina 2025 61(5):816 (CC BY 4.0) - Figure 1 = Lung US B-lines
    if not res2:
        res2 = download_from_html_article(
            stem="lung_b_lines_edema",
            qmd_expected="lung_b_lines_edema.jpg",
            article_url="https://www.mdpi.com/1648-9144/61/5/816",
            img_patterns=[
                r'(?:https?:)?//www\.mdpi\.com/medicina/medicina-61-00816/article_deploy/html/images/medicina-61-00816-g001[^"\'\s<>]*\.(?:png|jpg|jpeg)',
                r'/medicina/medicina-61-00816/article_deploy/html/images/medicina-61-00816-g001[^"\'\s<>]*\.(?:png|jpg|jpeg)',
            ],
            attribution="Medicina 2025, 61(5), 816 (MDPI Open Access)",
            license_label="CC BY 4.0",
        )

    if res2:
        print(f"   [OK] {res2['saved_as']} <- {res2['title']} ({res2['license']})")
        added.append(res2)
        if res2["saved_as"] != res2["qmd_expected"]:
            ext_changes.append((res2["qmd_expected"], res2["saved_as"]))
    else:
        print("   [MISS] lung_b_lines_edema")
        still_missing.append("lung_b_lines_edema.jpg")

    if added:
        update_attribution_manifest(added)
        print(f"\nAttribution manifest updated (preserving previous entries): {OUT_DIR / 'ATTRIBUTION.md'}")

    if ext_changes:
        print("\n[ACTION NEEDED] Update extension(s) in volume_status_assessment.qmd for pdfLaTeX:")
        for old_name, new_name in ext_changes:
            print(f"  Replace: images/volume/{old_name}  -->  images/volume/{new_name}")

    if still_missing:
        print("\nStill missing:", ", ".join(still_missing))
        return 1

    print("\nDone! Inspect all 4 files in images/volume/ before running quarto render.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
