#!/usr/bin/env python3
"""
Pure Python 3 downloader (Windows cmd.exe compatible, stdlib only)
for Thoracic & Lung Ultrasound open-licensed raster images (.jpg / .png)
using NIH/NLM Open-i (PubMed Central Open Access, CC BY) + Wikimedia Commons API.

Usage in Windows cmd.exe:
    python3 download_thoracic_usg_images.py --sync-qmd
"""

import argparse
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

OUT_DIR = Path("images") / "thoracic_usg"
QMD_FILE = Path("thoracic_usg.qmd")

OPENI_API = "https://openi.nlm.nih.gov/api/search"
OPENI_BASE = "https://openi.nlm.nih.gov"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = (
    "WiryadanaNotebookBot/1.1 "
    "(https://github.com/wiryadana/the_wiryadana_notebooks; educational Quarto book)"
)

ALLOWED_MIMES = {"image/jpeg", "image/png"}
BLOCKED_EXTS = {
    ".pdf", ".ogv", ".webm", ".gif", ".tif", ".tiff",
    ".svg", ".webp", ".mp4", ".ogg", ".mov", ".avi",
}
ALLOWED_LICENSE_KEYWORDS = ("cc0", "cc-by", "cc by", "public domain", "pd")

IMAGE_SPECS = [
    {
        "stem": "normal_a_vs_b_lines",
        "default_ext": ".jpg",
        "label": "Normal A-lines and B-lines on Lung Ultrasound",
        "openi_queries": [
            "lung ultrasound A-lines B-lines",
            "B-lines pulmonary edema lung ultrasound",
        ],
        "commons_queries": [
            "lung ultrasound B-lines",
            "lung ultrasound A-lines",
            "B lines ultrasound",
        ],
        "positive_terms": ["b-line", "b line", "a-line", "a line", "pleural", "lung", "ultrasound", "sonograph"],
        "negative_terms": ["thyroid", "fetal", "liver", "kidney", "carotid", "breast"],
    },
    {
        "stem": "m_mode_seashore_barcode",
        "default_ext": ".png",
        "label": "M-mode Seashore Sign vs Stratosphere/Barcode Sign (Pneumothorax)",
        "openi_queries": [
            "seashore sign barcode sign lung ultrasound",
            "stratosphere sign pneumothorax M-mode ultrasound",
            "lung point pneumothorax M-mode ultrasound",
        ],
        "commons_queries": [
            "seashore sign ultrasound",
            "pneumothorax M-mode",
            "lung point ultrasound",
            "pneumothorax ultrasound",
        ],
        "positive_terms": ["seashore", "barcode", "stratosphere", "m-mode", "pneumothorax", "lung point", "sliding"],
        "negative_terms": ["echocardiogram", "mitral", "tricuspid", "tapse", "fetal"],
    },
    {
        "stem": "pneumonia_air_bronchograms",
        "default_ext": ".jpg",
        "label": "Lung Consolidation and Air Bronchograms in Pneumonia",
        "openi_queries": [
            "dynamic air bronchogram lung ultrasound pneumonia",
            "lung consolidation air bronchogram ultrasound",
            "hepatization pneumonia lung ultrasound",
        ],
        "commons_queries": [
            "air bronchogram ultrasound",
            "lung consolidation ultrasound",
            "pneumonia ultrasound",
        ],
        "positive_terms": ["bronchogram", "consolidation", "hepatization", "shred", "pneumonia", "ultrasound"],
        "negative_terms": ["chest radiograph only", "fetal", "abdominal", "thyroid"],
    },
    {
        "stem": "pleural_effusion_septated",
        "default_ext": ".jpg",
        "label": "Pleural Effusion with Septations on Thoracic Ultrasound",
        "openi_queries": [
            "septated pleural effusion ultrasound fibrin",
            "complex pleural effusion empyema thoracic ultrasound",
            "pleural effusion thoracic ultrasound",
        ],
        "commons_queries": [
            "septated pleural effusion",
            "pleural effusion ultrasound",
            "empyema ultrasound",
        ],
        "positive_terms": ["pleural effusion", "septat", "fibrin", "empyema", "pleural", "thoracic", "ultrasound"],
        "negative_terms": ["pericardial", "ascites", "ovarian", "knee", "joint"],
    },
]


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    return " ".join(html.unescape(text).split())


def http_get_json(url: str, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def validate_raster_bytes(data: bytes) -> str:
    """Verify genuine JPEG or PNG magic header bytes for pdfLaTeX safety."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return ""


def download_and_verify(url: str) -> Tuple[bytes, str]:
    parsed_ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if parsed_ext in BLOCKED_EXTS:
        raise ValueError(f"Blocked file extension in URL: {parsed_ext}")

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=45) as resp:
        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype and ctype not in ALLOWED_MIMES:
            raise ValueError(f"Blocked Content-Type: {ctype}")
        data = resp.read()
        detected = validate_raster_bytes(data)
        if not detected:
            raise ValueError("Payload failed JPEG/PNG magic-byte verification")
        if len(data) < 8000:
            raise ValueError(f"Image too small ({len(data)} bytes); skipping thumbnail")
        return data, detected


def score_text(text: str, pos_terms: List[str], neg_terms: List[str]) -> int:
    low = text.lower()
    score = 0
    for term in pos_terms:
        if term in low:
            score += 3
    if "ultrasound" in low or "sonograph" in low or "ultrasonograph" in low:
        score += 2
    for term in neg_terms:
        if term in low:
            score -= 4
    return score


def search_openi(spec: dict) -> List[dict]:
    """Search NIH/NLM Open-i (PubMed Central Open Access) strictly filtered to CC BY."""
    candidates: List[dict] = []
    seen_urls = set()

    for query in spec["openi_queries"]:
        for use_modality in (True, False):
            params = {
                "query": query,
                "m": "1",
                "n": "12",
                "lic": "by",  # Strict CC BY Open Access filter
            }
            if use_modality:
                params["it"] = "u"  # Ultrasound modality filter

            url = f"{OPENI_API}?{urllib.parse.urlencode(params)}"
            try:
                payload = http_get_json(url, timeout=25)
            except Exception as exc:
                print(f"  [WARN] Open-i query failed ({query}): {exc}")
                break

            items = payload.get("list") or []
            for item in items:
                img_rel = item.get("imgLarge") or ""
                if not img_rel:
                    continue
                img_url = img_rel if img_rel.startswith("http") else f"{OPENI_BASE}{img_rel}"
                if img_url in seen_urls:
                    continue

                ext = Path(urllib.parse.urlparse(img_url).path).suffix.lower()
                if ext in BLOCKED_EXTS:
                    continue

                title = strip_html(item.get("title", ""))
                caption = strip_html(item.get("imgCaption", ""))
                combined = f"{title} {caption}"
                score = score_text(combined, spec["positive_terms"], spec["negative_terms"])
                if score < 4:
                    continue

                pmcid = item.get("pmcid") or item.get("pmc_id") or ""
                if pmcid and not str(pmcid).upper().startswith("PMC"):
                    pmcid = f"PMC{pmcid}"
                source_page = (
                    f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
                    if pmcid
                    else f"{OPENI_BASE}/detailedresult?img={urllib.parse.quote(item.get('uid', ''))}"
                )
                authors = strip_html(item.get("authors", "")) or "PMC Open Access Authors"
                journal = strip_html(item.get("journal_title", ""))
                artist = f"{authors} ({journal})" if journal else authors

                seen_urls.add(img_url)
                candidates.append(
                    {
                        "source": "NLM Open-i (PMC OA)",
                        "score": score + 2,  # Slight preference for peer-reviewed PMC OA clips
                        "title": title[:140] or pmcid or "PMC Open Access Ultrasound Figure",
                        "download_url": img_url,
                        "source_page": source_page,
                        "license_short": "CC BY (PMC Open Access)",
                        "license_url": "https://creativecommons.org/licenses/by/4.0/",
                        "artist": artist[:140],
                    }
                )
            if candidates:
                break

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def is_open_commons_license(lic_short: str, lic_url: str) -> bool:
    combined = f"{lic_short} {lic_url}".lower()
    return any(k in combined for k in ALLOWED_LICENSE_KEYWORDS)


def search_commons(spec: dict) -> List[dict]:
    """Search Wikimedia Commons File namespace with strict MIME and license checks."""
    candidates: List[dict] = []
    seen_titles = set()

    for query in spec["commons_queries"]:
        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": query,
            "gsrlimit": "15",
            "prop": "imageinfo",
            "iiprop": "url|mime|size|extmetadata",
            "iiurlwidth": "1200",
        }
        url = f"{COMMONS_API}?{urllib.parse.urlencode(params)}"
        try:
            payload = http_get_json(url, timeout=25)
        except Exception as exc:
            print(f"  [WARN] Commons query failed ({query}): {exc}")
            continue

        pages = payload.get("query", {}).get("pages", {})
        for page in pages.values():
            title = page.get("title", "")
            if title in seen_titles:
                continue
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]

            mime = (info.get("mime") or "").lower()
            orig_url = info.get("url") or ""
            thumb_url = info.get("thumburl") or orig_url
            ext = Path(urllib.parse.urlparse(orig_url).path).suffix.lower()

            if ext in BLOCKED_EXTS or mime not in ALLOWED_MIMES:
                continue
            if info.get("width", 0) < 300 or info.get("height", 0) < 200:
                continue

            meta = info.get("extmetadata", {})
            lic_short = strip_html(meta.get("LicenseShortName", {}).get("value", ""))
            lic_url = strip_html(meta.get("LicenseUrl", {}).get("value", ""))
            if not is_open_commons_license(lic_short, lic_url):
                continue

            desc = strip_html(meta.get("ImageDescription", {}).get("value", ""))
            artist = strip_html(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons Contributor"
            score = score_text(f"{title} {desc}", spec["positive_terms"], spec["negative_terms"])
            if score < 3:
                continue

            dl_url = (
                thumb_url
                if thumb_url and Path(urllib.parse.urlparse(thumb_url).path).suffix.lower() in {".jpg", ".jpeg", ".png"}
                else orig_url
            )
            seen_titles.add(title)
            candidates.append(
                {
                    "source": "Wikimedia Commons",
                    "score": score,
                    "title": title,
                    "download_url": dl_url,
                    "source_page": info.get(
                        "descriptionurl",
                        f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(title)}",
                    ),
                    "license_short": lic_short or "Open License",
                    "license_url": lic_url,
                    "artist": artist[:140],
                }
            )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def sync_qmd_references(saved_map: Dict[str, str]) -> None:
    if not QMD_FILE.exists():
        print(f"[SYNC] {QMD_FILE} not found in current folder; skipping auto-sync.")
        return
    content = QMD_FILE.read_text(encoding="utf-8")
    updated = content
    changes = 0
    for stem, actual_filename in saved_map.items():
        pattern = re.compile(rf"images/thoracic_usg/{re.escape(stem)}\.(?:jpg|jpeg|png)")
        replacement = f"images/thoracic_usg/{actual_filename}"
        new_text, count = pattern.subn(replacement, updated)
        if count > 0 and new_text != updated:
            changes += count
            updated = new_text
    if changes > 0:
        QMD_FILE.write_text(updated, encoding="utf-8")
        print(f"[SYNC] Updated {changes} image path extension(s) in {QMD_FILE}.")
    else:
        print(f"[SYNC] All image paths in {QMD_FILE} already match downloaded filenames.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Download open-licensed Thoracic & Lung US images.")
    parser.add_argument(
        "--sync-qmd",
        action="store_true",
        help="Automatically sync .jpg/.png extensions inside thoracic_usg.qmd to match downloaded files.",
    )
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    attribution_rows = []
    saved_map: Dict[str, str] = {}
    success_count = 0

    print(f"Target directory: {OUT_DIR.resolve()}")
    print("Searching NIH/NLM Open-i (PMC CC BY) and Wikimedia Commons API...\n")

    for spec in IMAGE_SPECS:
        stem = spec["stem"]
        print(f"[SEARCH] {stem} -> {spec['label']}")

        # Combine Open-i (PMC OA) + Wikimedia Commons candidates, ranked by relevance score
        candidates = search_openi(spec) + search_commons(spec)
        candidates.sort(key=lambda c: c["score"], reverse=True)

        downloaded = False
        for cand in candidates[:8]:
            try:
                img_bytes, detected_mime = download_and_verify(cand["download_url"])
            except Exception as exc:
                print(f"  [SKIP] Candidate rejected ({cand['source']}): {exc}")
                continue

            actual_ext = ".png" if detected_mime == "image/png" else ".jpg"
            # Clean any stale file with opposite extension for the same stem
            for old_ext in (".jpg", ".jpeg", ".png"):
                stale = OUT_DIR / f"{stem}{old_ext}"
                if stale.exists() and old_ext != actual_ext:
                    stale.unlink()

            out_path = OUT_DIR / f"{stem}{actual_ext}"
            out_path.write_bytes(img_bytes)
            saved_map[stem] = out_path.name
            success_count += 1
            downloaded = True

            print(f"  [OK] Saved {out_path.name} ({len(img_bytes) // 1024} KB, {detected_mime})")
            print(f"       Source  : {cand['source']} | {cand['title']}")
            print(f"       License : {cand['license_short']}")
            if actual_ext != spec["default_ext"]:
                print(
                    f"       [NOTE] Extension is {actual_ext} (default in qmd was {spec['default_ext']}). "
                    f"Run with --sync-qmd or update thoracic_usg.qmd."
                )
            print()

            attribution_rows.append(
                {
                    "local_file": out_path.name,
                    "label": spec["label"],
                    "source": cand["source"],
                    "title": cand["title"],
                    "artist": cand["artist"],
                    "license": cand["license_short"],
                    "license_url": cand["license_url"],
                    "source_page": cand["source_page"],
                }
            )
            break

        if not downloaded:
            print(f"  [FAIL] Could not download any verified open-licensed JPEG/PNG for {stem}.\n")

    # Write ATTRIBUTION.md
    attr_path = OUT_DIR / "ATTRIBUTION.md"
    lines = [
        "# Image Attribution - Thoracic & Lung Ultrasonography (`thoracic_usg.qmd`)",
        "",
        "All raster images in this directory were retrieved from NIH/NLM Open-i (PubMed Central",
        "Open Access, CC BY) or Wikimedia Commons under verified open licenses and checked via",
        "binary magic-byte validation for HTML and pdfLaTeX safety (JPEG/PNG only).",
        "",
        "| Local File | Clinical Topic | Source | Title | Author / Attribution | License | Source URL |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for row in attribution_rows:
        lic_txt = (
            f"[{row['license']}]({row['license_url']})"
            if row["license_url"].startswith("http")
            else row["license"]
        )
        safe_title = row["title"].replace("|", "-")
        safe_artist = row["artist"].replace("|", "-")
        lines.append(
            f"| `{row['local_file']}` | {row['label']} | {row['source']} | "
            f"{safe_title} | {safe_artist} | {lic_txt} | {row['source_page']} |"
        )

    attr_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if args.sync_qmd and saved_map:
        sync_qmd_references(saved_map)

    print(f"Done: {success_count}/{len(IMAGE_SPECS)} images downloaded.")
    print(f"Attribution manifest written to: {attr_path.resolve()}")
    return 0 if success_count == len(IMAGE_SPECS) else 1


if __name__ == "__main__":
    sys.exit(main())
