#!/usr/bin/env python3
"""
Pure Python 3 downloader for dengue_gb_edema (gallbladder wall edema / serosal effusion POCUS)
from Wikimedia Commons with strict open-license (CC0/CC-BY/CC-BY-SA/PD) & image-MIME verification.

Usage on Windows cmd.exe:
    python3 download_dengue_pocus.py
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
USER_AGENT = "WiryadanaNotebookQuartoBot/4.1 (Educational medical textbook; https://github.com/wiryadana)"

ALLOWED_MIMES = {"image/jpeg", "image/png"}
BLOCKED_EXT = (".pdf", ".djvu", ".ogv", ".webm", ".ogg", ".mp4", ".gif", ".tif", ".tiff", ".webp")
ALLOWED_LIC = ("cc0", "cc by", "cc-by", "public domain", "pd")


def http_get(url: str, timeout: int = 35) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
        return resp.read()


def http_get_json(params: dict) -> dict:
    return json.loads(http_get(f"{API_URL}?{urllib.parse.urlencode(params)}").decode("utf-8"))


def strip_html(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").replace("\n", " ").strip()


def is_open_license(lic: str) -> bool:
    low = (lic or "").lower()
    if any(b in low for b in ("by-nc", "-nc", "non-commercial", "by-nd", "-nd", "fair use", "copyrighted")):
        return False
    return any(t in low for t in ALLOWED_LIC)


def detect_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def search_titles(query: str, limit: int = 15) -> list[str]:
    data = http_get_json(
        {
            "action": "query",
            "format": "json",
            "list": "search",
            "srnamespace": "6",
            "srsearch": query,
            "srlimit": str(limit),
        }
    )
    return [
        h["title"]
        for h in data.get("query", {}).get("search", [])
        if not any(h["title"].lower().endswith(e) for e in BLOCKED_EXT)
    ]


def fetch_best(titles: list[str], keywords: tuple[str, ...]) -> Optional[dict]:
    if not titles:
        return None
    data = http_get_json(
        {
            "action": "query",
            "format": "json",
            "titles": "|".join(titles[:20]),
            "prop": "imageinfo",
            "iiprop": "url|mime|size|extmetadata",
        }
    )
    cands = []
    for page in data.get("query", {}).get("pages", {}).values():
        if "missing" in page or "imageinfo" not in page:
            continue
        title = page.get("title", "")
        info = page["imageinfo"][0]
        if (info.get("mime") or "").lower() not in ALLOWED_MIMES:
            continue
        if int(info.get("width") or 0) < 280 or int(info.get("height") or 0) < 180:
            continue
        meta = info.get("extmetadata", {})
        lic = strip_html(meta.get("LicenseShortName", {}).get("value", ""))
        if not is_open_license(lic):
            continue
        desc = strip_html(meta.get("ImageDescription", {}).get("value", ""))
        text = f"{title} {desc}".lower()
        if any(b in text for b in ("pathology", "histology", "specimen", "gross", "diagram")):
            continue
        score = sum(3 if k in title.lower() else (1 if k in text else 0) for k in keywords)
        if score >= 2:
            cands.append(
                (
                    score,
                    {
                        "title": title,
                        "url": info.get("url", ""),
                        "description_url": info.get("descriptionurl", ""),
                        "license": lic,
                        "artist": strip_html(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons contributor",
                    },
                )
            )
    cands.sort(key=lambda x: x[0], reverse=True)
    for _, c in cands[:6]:
        try:
            raw = http_get(c["url"])
            ext = detect_ext(raw)
            if ext and len(raw) >= 10_000:
                out_path = OUT_DIR / f"dengue_gb_edema{ext}"
                out_path.write_bytes(raw)
                c["saved_as"] = out_path.name
                return c
        except Exception:
            continue
    return None


def append_manifest(item: dict) -> None:
    manifest = OUT_DIR / "ATTRIBUTION.md"
    rows: dict[str, str] = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.startswith("| `") and "` |" in line:
                rows[line.split("`")[1]] = line
    rows[item["saved_as"]] = (
        f"| `{item['saved_as']}` | {item['title']} | {item['artist']} | "
        f"{item['license']} | {item['description_url'] or item['url']} |"
    )
    lines = [
        "# Image Attribution & License Manifest (`images/volume/`)",
        "",
        "| Local File | Source Title | Author / Attribution | License | Source URL |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ] + [rows[k] for k in sorted(rows)]
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    queries = [
        "cholecystitis ultrasound wall thickening",
        "gallbladder edema ultrasound",
        "ascites Morison pouch ultrasound",
        "pleural effusion sonography",
    ]
    found: list[str] = []
    for q in queries:
        for t in search_titles(q, limit=12):
            if t not in found:
                found.append(t)
        time.sleep(0.35)

    res = fetch_best(
        found,
        keywords=("gallbladder", "wall", "thickening", "edema", "ascites", "morison", "pleural effusion", "ultrasound", "sonography"),
    )
    if res:
        append_manifest(res)
        print(f"[OK] {res['saved_as']} <- {res['title']} ({res['license']})")
        print(f"     Source: {res['description_url']}")
        return 0
    print("[MISS] Could not find an open-licensed gallbladder/serosal effusion ultrasound on Wikimedia Commons.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
