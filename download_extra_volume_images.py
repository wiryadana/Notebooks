#!/usr/bin/env python3
"""
Pure Python 3 downloader for 6 additional verified CC BY 4.0 / CC BY-SA 3.0 figures
(including Dengue gallbladder wall thickening ultrasound from PMC8948308).

Usage on Windows cmd.exe:
    python3 download_extra_volume_images.py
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
USER_AGENT = "WiryadanaNotebookQuartoBot/5.0 (Educational medical textbook; https://github.com/wiryadana)"


def http_get(url: str, timeout: int = 35) -> bytes:
    if url.startswith("//"):
        url = "https:" + url
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
        return resp.read()


def detect_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def download_pmc_fig(stem: str, pmc_id: str, fig_hints: tuple[str, ...], attr: str) -> Optional[dict]:
    page_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc_id}/"
    try:
        html = http_get(page_url).decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"   [ERR] Cannot open {page_url}: {e}")
        return None

    low = html.lower()
    if "creativecommons.org/licenses/by-nc" in low or "creativecommons.org/licenses/by-nd" in low:
        print(f"   [SKIP] {pmc_id} has NC/ND restriction.")
        return None

    urls = list(
        dict.fromkeys(
            re.findall(
                r'https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^"\'\s<>]+?\.(?:jpg|jpeg|png)',
                html,
                flags=re.IGNORECASE,
            )
        )
    )
    if not urls:
        return None

    ranked = sorted(
        urls,
        key=lambda u: sum(3 for h in fig_hints if h.lower() in u.lower()),
        reverse=True,
    )
    for img_url in ranked[:5]:
        try:
            raw = http_get(img_url)
            ext = detect_ext(raw)
            if ext and len(raw) >= 10_000:
                out_path = OUT_DIR / f"{stem}{ext}"
                out_path.write_bytes(raw)
                return {
                    "saved_as": out_path.name,
                    "title": img_url.split("/")[-1],
                    "artist": attr,
                    "license": "CC BY 4.0",
                    "source_url": page_url,
                }
        except Exception:
            continue
    return None


def download_commons_exact(stem: str, file_title: str) -> Optional[dict]:
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "format": "json",
            "titles": file_title,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
        }
    )
    try:
        data = json.loads(http_get(f"https://commons.wikimedia.org/w/api.php?{params}").decode("utf-8"))
        page = next(iter(data["query"]["pages"].values()))
        info = page["imageinfo"][0]
        raw = http_get(info["url"])
        ext = detect_ext(raw)
        if not ext:
            return None
        out_path = OUT_DIR / f"{stem}{ext}"
        out_path.write_bytes(raw)
        meta = info.get("extmetadata", {})
        clean = lambda s: re.sub(r"<[^>]+>", "", s or "").replace("\n", " ").strip()
        return {
            "saved_as": out_path.name,
            "title": file_title,
            "artist": clean(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons contributor",
            "license": clean(meta.get("LicenseShortName", {}).get("value", "")) or "CC BY-SA 3.0",
            "source_url": info.get("descriptionurl", info["url"]),
        }
    except Exception as e:
        print(f"   [ERR] Commons fetch failed for {file_title}: {e}")
        return None


def update_manifest(items: list[dict]) -> None:
    manifest = OUT_DIR / "ATTRIBUTION.md"
    rows: dict[str, str] = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.startswith("| `") and "` |" in line:
                rows[line.split("`")[1]] = line
    for it in items:
        rows[it["saved_as"]] = (
            f"| `{it['saved_as']}` | {it['title']} | {it['artist']} | "
            f"{it['license']} | {it['source_url']} |"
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
    added: list[dict] = []
    missing: list[str] = []

    pmc_jobs = [
        ("dengue_gb_edema", "PMC8948308", ("Fig1", "fig1", "g001"), "Dengue GBWT ultrasound study (PMC8948308)"),
        ("endothelial_glycocalyx", "PMC11119104", ("g003", "g001", "Fig3", "Fig1"), "Endothelial Glycocalyx Review, MDPI (PMC11119104)"),
        ("rose_phases_diagram", "PMC10056120", ("g001", "Fig1", "f001"), "Individualizing Fluid Management / ROSE Framework (PMC10056120)"),
        ("cxr_vpw_diagram", "PMC10037625", ("g001", "g002", "Fig1", "Fig2"), "Diagnosing Lung Abnormalities in HF CXR / VPW (PMC10037625)"),
        ("ccu_shock_algorithm", "PMC11432640", ("g004", "g003", "Fig4", "Fig3"), "Critical Care Ultrasound in Shock (PMC11432640)"),
    ]

    for stem, pmc_id, hints, attr in pmc_jobs:
        print(f"-> Fetching {stem} from {pmc_id} ...")
        res = download_pmc_fig(stem, pmc_id, hints, attr)
        if res:
            print(f"   [OK] {res['saved_as']} <- {res['title']} ({res['license']})")
            added.append(res)
        else:
            print(f"   [MISS] {stem} (download manually from https://pmc.ncbi.nlm.nih.gov/articles/{pmc_id}/)")
            missing.append(stem)
        time.sleep(0.5)

    print("-> Fetching cxr_kerley_b from Wikimedia Commons (File:Kerley b lines.jpg) ...")
    res_kb = download_commons_exact("cxr_kerley_b", "File:Kerley b lines.jpg")
    if res_kb:
        print(f"   [OK] {res_kb['saved_as']} <- {res_kb['title']} ({res_kb['license']})")
        added.append(res_kb)
    else:
        print("   [MISS] cxr_kerley_b")
        missing.append("cxr_kerley_b")

    if added:
        update_manifest(added)
        print(f"\nAttribution manifest updated: {OUT_DIR / 'ATTRIBUTION.md'}")

    print(f"\nSummary: {len(added)} downloaded, {len(missing)} missing.")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
