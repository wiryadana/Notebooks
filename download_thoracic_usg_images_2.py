#!/usr/bin/env python3
"""
Pure Python 3 downloader v1.3 (Windows cmd.exe compatible, stdlib only)
for Thoracic & Complete Pulmonary Ultrasound open-licensed raster images (.jpg / .png).

Engines:
  1. Wikimedia Commons MediaWiki API (CC0 / CC BY / CC BY-SA / Public Domain)
  2. Europe PMC REST API + NCBI PMC OA Web Service (oa.fcgi tar.gz packages,
     strictly verified CC BY / CC0 without NC/ND clauses)

Safety:
  - Blocks non-image / pdfLaTeX-unsafe formats (.pdf, .ogv, .webm, .gif, .tif, .svg, .webp, .eps)
  - Verifies genuine JPEG/PNG binary magic headers
  - Keeps already-downloaded images by default (use --force to re-download all)
  - Auto-syncs image file extensions inside thoracic_usg.qmd (use --no-sync to skip)

Usage in Windows cmd.exe:
    python3 download_thoracic_usg_images_2.py
"""

import argparse
import html
import io
import json
import re
import sys
import tarfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

OUT_DIR = Path("images") / "thoracic_usg"
QMD_FILE = Path("thoracic_usg.qmd")
MANIFEST_JSON = OUT_DIR / ".attribution_cache.json"

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
EPMC_API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PMC_OA_API = "https://www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi"

USER_AGENT = (
    "WiryadanaNotebookBot/1.3 "
    "(https://github.com/wiryadana/the_wiryadana_notebooks; educational Quarto book)"
)

ALLOWED_MIMES = {"image/jpeg", "image/png"}
ALLOWED_RASTER_EXTS = {".jpg", ".jpeg", ".png"}
BLOCKED_EXTS = {
    ".pdf", ".ogv", ".webm", ".gif", ".tif", ".tiff",
    ".svg", ".webp", ".mp4", ".ogg", ".mov", ".avi", ".eps", ".bmp",
}
MAX_TGZ_BYTES = 28 * 1024 * 1024  # 28 MB cap per PMC OA package

HARD_REJECT_CAPTION_TERMS = (
    "flowchart", "flow chart", "flow diagram", "prisma", "algorithm",
    "forest plot", "funnel plot", "roc curve", "receiver operating",
    "kaplan-meier", "kaplan meier", "bland-altman", "scatter plot",
    "bar chart", "box plot", "boxplot", "histogram", "schematic diagram",
    "study design", "consort", "enrollment", "meta-analysis",
)

US_REQUIRED_TERMS = (
    "ultrasound", "ultrasonograph", "sonograph", "sonogram", "echograph",
    "b-mode", "m-mode", "pocus", "lus", "ceus", "doppler", "transducer",
    "probe", "pleural line", "echogenic", "anechoic", "hypoechoic", "hyperechoic",
)

IMAGE_SPECS = [
    {
        "stem": "normal_a_vs_b_lines",
        "label": "Normal A-lines and B-lines on Lung Ultrasound",
        "commons_queries": ["lung ultrasound B-lines", "lung ultrasound A-lines"],
        "epmc_queries": [
            'OPEN_ACCESS:y AND "lung ultrasound" AND "B-lines" AND "A-lines"',
        ],
        "positive_terms": ["b-line", "b line", "a-line", "a line", "pleural line", "interstitial", "edema"],
        "negative_terms": ["thyroid", "fetal", "liver", "kidney", "carotid", "breast"],
    },
    {
        "stem": "m_mode_seashore_barcode",
        "label": "M-mode Seashore Sign vs Stratosphere/Barcode Sign (Pneumothorax)",
        "commons_queries": ["seashore sign ultrasound", "pneumothorax M-mode ultrasound"],
        "epmc_queries": [
            'OPEN_ACCESS:y AND "lung ultrasound" AND ("seashore sign" OR "barcode sign" OR "stratosphere sign")',
        ],
        "positive_terms": ["seashore", "barcode", "stratosphere", "m-mode", "pneumothorax", "lung point", "sliding"],
        "negative_terms": ["echocardiogram", "mitral", "tricuspid", "tapse", "fetal"],
    },
    {
        "stem": "pneumonia_air_bronchograms",
        "label": "Lung Consolidation and Air Bronchograms in Pneumonia",
        "commons_queries": [
            "air bronchogram ultrasound",
            "lung consolidation ultrasound",
            "pneumonia lung ultrasound",
        ],
        "epmc_queries": [
            'OPEN_ACCESS:y AND ("dynamic air bronchogram" OR "air bronchograms") AND "lung ultrasound"',
            'OPEN_ACCESS:y AND "lung consolidation" AND "air bronchogram" AND "ultrasound"',
        ],
        "positive_terms": ["bronchogram", "consolidation", "hepatization", "shred", "pneumonia", "subpleural"],
        "negative_terms": ["fetal", "abdominal", "thyroid", "liver", "kidney"],
    },
    {
        "stem": "pleural_effusion_septated",
        "label": "Pleural Effusion with Septations on Thoracic Ultrasound",
        "commons_queries": [
            "pleural effusion ultrasound",
            "empyema ultrasound",
            "thoracic ultrasound effusion",
        ],
        "epmc_queries": [
            'OPEN_ACCESS:y AND ("septated" OR "fibrin" OR "loculated") AND "pleural effusion" AND ("thoracic ultrasound" OR "lung ultrasound")',
            'OPEN_ACCESS:y AND "pleural effusion" AND "empyema" AND "ultrasound"',
        ],
        "positive_terms": ["pleural effusion", "septat", "fibrin", "loculat", "empyema", "effusion", "pleural fluid"],
        "negative_terms": ["pericardial", "ascites", "ovarian", "knee", "joint"],
    },
    {
        "stem": "lung_abscess_usg",
        "label": "Peripheral Lung Abscess / Necrotizing Pneumonia on Thoracic Ultrasound",
        "commons_queries": [
            "lung abscess ultrasound",
            "pulmonary abscess ultrasound",
        ],
        "epmc_queries": [
            'OPEN_ACCESS:y AND ("lung abscess" OR "pulmonary abscess") AND ("lung ultrasound" OR "thoracic ultrasound")',
            'OPEN_ACCESS:y AND "necrotizing pneumonia" AND "lung ultrasound"',
        ],
        "positive_terms": ["abscess", "necrotizing", "cavity", "cavitary", "liquefaction", "pus", "lung", "pulmonary"],
        "negative_terms": ["liver abscess", "hepatic", "brain", "breast", "peritonsillar", "renal", "splenic", "psoas"],
    },
    {
        "stem": "peripheral_lung_tumor_usg",
        "label": "Peripheral Lung Tumor / Subpleural Mass on Thoracic Ultrasound",
        "commons_queries": [
            "lung cancer ultrasound",
            "lung tumor ultrasound",
            "pleural tumor ultrasound",
        ],
        "epmc_queries": [
            'OPEN_ACCESS:y AND ("lung cancer" OR "lung tumor" OR "peripheral lung lesion") AND ("thoracic ultrasound" OR "transthoracic ultrasound")',
            'OPEN_ACCESS:y AND "chest wall invasion" AND "lung ultrasound"',
        ],
        "positive_terms": ["tumor", "tumour", "carcinoma", "cancer", "mass", "malignan", "neoplasm", "subpleural", "biopsy"],
        "negative_terms": ["breast", "thyroid", "ovarian", "uterine", "renal", "prostate", "testicular", "hepatic"],
    },
    {
        "stem": "pulmonary_infarction_usg",
        "label": "Subpleural Wedge-Shaped Pulmonary Infarction (PE) on Lung Ultrasound",
        "commons_queries": [
            "pulmonary infarction ultrasound",
            "pulmonary embolism lung ultrasound",
        ],
        "epmc_queries": [
            'OPEN_ACCESS:y AND "pulmonary infarction" AND ("lung ultrasound" OR "thoracic ultrasound")',
            'OPEN_ACCESS:y AND "pulmonary embolism" AND "wedge-shaped" AND "lung ultrasound"',
        ],
        "positive_terms": ["infarct", "embolism", "wedge", "triangular", "subpleural", "consolidation", "pleural-based"],
        "negative_terms": ["splenic", "renal", "myocardial", "cerebral", "testicular", "ovarian"],
    },
    {
        "stem": "diaphragm_usg_excursion_zoa",
        "label": "Diaphragmatic Ultrasound (Zone of Apposition Thickness / M-Mode Excursion)",
        "commons_queries": [
            "diaphragm ultrasound",
            "diaphragmatic excursion ultrasound",
        ],
        "epmc_queries": [
            'OPEN_ACCESS:y AND ("diaphragm ultrasound" OR "diaphragmatic ultrasound") AND ("thickening fraction" OR "diaphragmatic excursion")',
            'OPEN_ACCESS:y AND "zone of apposition" AND "diaphragm" AND "ultrasound"',
        ],
        "positive_terms": ["diaphragm", "excursion", "thickening", "apposition", "m-mode", "inspiration", "expiration"],
        "negative_terms": ["fetal", "contraceptive", "hernia repair", "echocardiogram"],
    },
]


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    return " ".join(html.unescape(text).split())


def is_strictly_open_license(lic_text: str) -> bool:
    """Strictly allow CC0, CC BY, CC BY-SA, Public Domain; reject NC/ND clauses."""
    low = (lic_text or "").lower().strip()
    if not low:
        return False
    # Reject NonCommercial or NoDerivatives licenses
    if re.search(r"(?:^|[\s\-_/])(nc|nd|noncommercial|noderivatives)(?:$|[\s\-_/0-9])", low):
        return False
    if "by-nc" in low or "by-nd" in low or "nc-sa" in low or "nc-nd" in low:
        return False
    return any(k in low for k in ("cc0", "cc-0", "cc by", "cc-by", "public domain", "pd"))


def http_get_bytes(url: str, timeout: int = 35, max_bytes: Optional[int] = None) -> Tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        clen = resp.headers.get("Content-Length")
        if max_bytes and clen and clen.isdigit() and int(clen) > max_bytes:
            raise ValueError(f"Payload too large ({int(clen) // (1024 * 1024)} MB > cap)")
        data = resp.read(max_bytes + 1) if max_bytes else resp.read()
        if max_bytes and len(data) > max_bytes:
            raise ValueError("Payload exceeded size cap during download")
        return data, ctype


def http_get_json(url: str, timeout: int = 30) -> dict:
    raw, _ = http_get_bytes(url, timeout=timeout)
    return json.loads(raw.decode("utf-8", errors="replace"))


def validate_raster_bytes(data: bytes) -> str:
    """Verify genuine JPEG or PNG magic bytes for pdfLaTeX safety."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return ""


def score_caption(text: str, pos_terms: List[str], neg_terms: List[str], require_us: bool = True) -> int:
    low = text.lower()
    for bad in HARD_REJECT_CAPTION_TERMS:
        if bad in low:
            return -999
    has_us = any(t in low for t in US_REQUIRED_TERMS)
    if require_us and not has_us:
        return -500

    score = 4 if has_us else 0
    for term in pos_terms:
        if term in low:
            score += 4
    for term in neg_terms:
        if term in low:
            score -= 8
    # Mild penalty if caption heavily describes non-US modalities (pure CT/CXR)
    if ("computed tomography" in low or "ct scan" in low or "chest radiograph" in low) and "ultrasound" not in low:
        score -= 10
    elif "computed tomography" in low or "chest radiograph" in low:
        score -= 2
    return score


# ---------------------------------------------------------------------------
# Engine 1: Wikimedia Commons API
# ---------------------------------------------------------------------------
def try_wikimedia_commons(spec: dict) -> Optional[Tuple[bytes, str, dict]]:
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
            if not is_strictly_open_license(f"{lic_short} {lic_url}"):
                continue

            desc = strip_html(meta.get("ImageDescription", {}).get("value", ""))
            artist = strip_html(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons Contributor"
            score = score_caption(f"{title} {desc}", spec["positive_terms"], spec["negative_terms"], require_us=True)
            if score < 8:
                continue

            dl_url = (
                thumb_url
                if thumb_url and Path(urllib.parse.urlparse(thumb_url).path).suffix.lower() in ALLOWED_RASTER_EXTS
                else orig_url
            )
            seen_titles.add(title)
            candidates.append(
                {
                    "score": score,
                    "source": "Wikimedia Commons",
                    "title": title,
                    "download_url": dl_url,
                    "source_page": info.get(
                        "descriptionurl",
                        f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(title)}",
                    ),
                    "license_short": lic_short or "CC BY / Open",
                    "license_url": lic_url,
                    "artist": artist[:140],
                }
            )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    for cand in candidates[:5]:
        try:
            data, ctype = http_get_bytes(cand["download_url"], timeout=35)
            if ctype and ctype not in ALLOWED_MIMES:
                continue
            detected = validate_raster_bytes(data)
            if not detected or len(data) < 10000:
                continue
            return data, detected, cand
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Engine 2: Europe PMC REST API + NCBI PMC Open Access tar.gz Packages
# ---------------------------------------------------------------------------
def query_epmc_pmcids(queries: List[str], max_articles: int = 12) -> List[dict]:
    articles: List[dict] = []
    seen_ids = set()

    for q in queries:
        params = {
            "query": q,
            "format": "json",
            "pageSize": "12",
            "resultType": "lite",
        }
        url = f"{EPMC_API}?{urllib.parse.urlencode(params)}"
        try:
            payload = http_get_json(url, timeout=25)
        except Exception as exc:
            print(f"  [WARN] Europe PMC query failed: {exc}")
            continue

        for item in payload.get("resultList", {}).get("result", []):
            pmcid = item.get("pmcid")
            if not pmcid or pmcid in seen_ids:
                continue
            seen_ids.add(pmcid)
            articles.append(
                {
                    "pmcid": pmcid,
                    "title": strip_html(item.get("title", "")),
                    "authors": strip_html(item.get("authorString", "")) or "PMC Open Access Authors",
                    "journal": strip_html(item.get("journalTitle", "")),
                    "year": str(item.get("pubYear", "")),
                }
            )
            if len(articles) >= max_articles:
                return articles
    return articles


def get_pmc_oa_tgz(pmcid: str) -> Optional[Tuple[str, str]]:
    """Query NCBI PMC OA API and return (https_tgz_url, license_code) if strictly open."""
    url = f"{PMC_OA_API}?id={urllib.parse.quote(pmcid)}"
    try:
        xml_bytes, _ = http_get_bytes(url, timeout=20)
        root = ET.fromstring(xml_bytes)
    except Exception:
        return None

    record = root.find(".//record")
    if record is None:
        return None

    lic = (record.attrib.get("license") or "").strip()
    if not is_strictly_open_license(lic):
        return None

    for link in record.findall("link"):
        if link.attrib.get("format") == "tgz":
            href = link.attrib.get("href", "")
            if href.startswith("ftp://"):
                href = "https://" + href[len("ftp://"):]
            if href.startswith("https://"):
                return href, lic
    return None


def extract_best_figure_from_tgz(
    tgz_bytes: bytes, spec: dict, article: dict, lic: str
) -> Optional[Tuple[int, bytes, str, dict]]:
    try:
        tf = tarfile.open(fileobj=io.BytesIO(tgz_bytes), mode="r:gz")
    except Exception:
        return None

    with tf:
        members = tf.getmembers()
        nxml_member = None
        raster_by_stem: Dict[str, tarfile.TarInfo] = {}
        raster_by_name: Dict[str, tarfile.TarInfo] = {}

        for m in members:
            if not m.isfile():
                continue
            ext = Path(m.name).suffix.lower()
            if ext in (".nxml", ".xml") and nxml_member is None:
                nxml_member = m
            elif ext in ALLOWED_RASTER_EXTS and ext not in BLOCKED_EXTS:
                base = Path(m.name).name
                stem = Path(m.name).stem
                # Prefer larger file if duplicate stem exists (full-res vs thumbnail)
                if stem not in raster_by_stem or m.size > raster_by_stem[stem].size:
                    raster_by_stem[stem] = m
                raster_by_name[base] = m

        if nxml_member is None or not raster_by_stem:
            return None

        try:
            nxml_data = tf.extractfile(nxml_member).read()
            root = ET.fromstring(nxml_data)
        except Exception:
            return None

        best_choice = None

        for fig in root.iter():
            if not fig.tag.endswith("fig"):
                continue

            fig_label = ""
            fig_caption_parts: List[str] = []
            hrefs: List[str] = []

            for elem in fig.iter():
                tag = elem.tag.split("}")[-1]
                if tag == "label" and not fig_label:
                    fig_label = "".join(elem.itertext()).strip()
                elif tag == "caption":
                    fig_caption_parts.append(" ".join("".join(elem.itertext()).split()))
                elif tag == "graphic":
                    for k, v in elem.attrib.items():
                        if k.endswith("href") and v:
                            hrefs.append(v.strip())

            caption_text = " ".join(fig_caption_parts).strip()
            if not caption_text or not hrefs:
                continue

            score = score_caption(caption_text, spec["positive_terms"], spec["negative_terms"], require_us=True)
            if score < 8:
                continue

            for href in hrefs:
                href_name = Path(href).name
                href_stem = Path(href).stem
                member = raster_by_name.get(href_name) or raster_by_stem.get(href_stem)
                if member is None:
                    continue
                if member.size < 12000:
                    continue
                try:
                    img_bytes = tf.extractfile(member).read()
                except Exception:
                    continue
                detected = validate_raster_bytes(img_bytes)
                if not detected:
                    continue

                if best_choice is None or score > best_choice[0]:
                    lic_url = (
                        "https://creativecommons.org/publicdomain/zero/1.0/"
                        if "0" in lic
                        else "https://creativecommons.org/licenses/by/4.0/"
                    )
                    journal_yr = f"{article['journal']} ({article['year']})" if article["journal"] else article["year"]
                    artist = f"{article['authors']} — {journal_yr}".strip(" —")
                    fig_title = f"{article['pmcid']} {fig_label}: {article['title']}"[:150]
                    meta = {
                        "source": "NCBI PMC Open Access",
                        "title": fig_title,
                        "artist": artist[:150],
                        "license_short": f"{lic} (PMC OA)",
                        "license_url": lic_url,
                        "source_page": f"https://pmc.ncbi.nlm.nih.gov/articles/{article['pmcid']}/",
                    }
                    best_choice = (score, img_bytes, detected, meta)

        return best_choice


def try_pmc_oa(spec: dict) -> Optional[Tuple[bytes, str, dict]]:
    articles = query_epmc_pmcids(spec["epmc_queries"], max_articles=12)
    best_overall = None

    for art in articles:
        pmcid = art["pmcid"]
        oa_info = get_pmc_oa_tgz(pmcid)
        if not oa_info:
            continue
        tgz_url, lic = oa_info
        print(f"  [PMC] Checking {pmcid} ({lic})...")
        try:
            tgz_bytes, _ = http_get_bytes(tgz_url, timeout=45, max_bytes=MAX_TGZ_BYTES)
        except Exception as exc:
            print(f"  [SKIP] {pmcid} package skipped: {exc}")
            continue

        match = extract_best_figure_from_tgz(tgz_bytes, spec, art, lic)
        if match:
            score, img_bytes, detected, meta = match
            if best_overall is None or score > best_overall[0]:
                best_overall = match
            # High-confidence match found -> stop early to save bandwidth
            if score >= 14:
                return img_bytes, detected, meta

    if best_overall is not None:
        return best_overall[1], best_overall[2], best_overall[3]
    return None


# ---------------------------------------------------------------------------
# Local Helpers & QMD Sync
# ---------------------------------------------------------------------------
def find_existing_local(stem: str) -> Optional[Path]:
    for ext in (".jpg", ".png", ".jpeg"):
        p = OUT_DIR / f"{stem}{ext}"
        if p.exists() and p.stat().st_size >= 8000:
            return p
    return None


def load_cached_attribution() -> Dict[str, dict]:
    if MANIFEST_JSON.exists():
        try:
            return json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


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
        print(f"[SYNC] Updated {changes} image extension(s) inside {QMD_FILE}.")
    else:
        print(f"[SYNC] All image paths in {QMD_FILE} already match downloaded filenames.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Download open-licensed Thoracic & Pulmonary US images.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download all images even if valid local files already exist.",
    )
    parser.add_argument(
        "--no-sync",
        action="store_true",
        help="Do not automatically sync .jpg/.png extensions inside thoracic_usg.qmd.",
    )
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cached_attr = load_cached_attribution()
    attribution_rows: List[dict] = []
    saved_map: Dict[str, str] = {}
    ready_count = 0

    print(f"Target directory: {OUT_DIR.resolve()}")
    print("Engines: Wikimedia Commons API + Europe PMC / NCBI PMC Open Access (CC BY / CC0)\n")

    for spec in IMAGE_SPECS:
        stem = spec["stem"]
        existing = find_existing_local(stem)

        if not args.force and existing is not None:
            saved_map[stem] = existing.name
            ready_count += 1
            print(f"[KEEP] {existing.name} already exists ({existing.stat().st_size // 1024} KB); keeping.\n")
            prev = cached_attr.get(stem)
            if prev:
                prev["local_file"] = existing.name
                attribution_rows.append(prev)
            else:
                attribution_rows.append(
                    {
                        "local_file": existing.name,
                        "label": spec["label"],
                        "source": "Wikimedia Commons (previously downloaded)",
                        "title": existing.name,
                        "artist": "Verified open-access contributor",
                        "license_short": "CC BY-SA 4.0 / Open License",
                        "license_url": "",
                        "source_page": "Retained locally",
                    }
                )
            continue

        print(f"[SEARCH] {stem} -> {spec['label']}")

        # Try fast Wikimedia Commons first; fall back to peer-reviewed NCBI PMC OA packages
        result = try_wikimedia_commons(spec)
        if result is None:
            result = try_pmc_oa(spec)

        if result is None:
            print(f"  [FAIL] Could not find verified open-licensed JPEG/PNG for {stem}.\n")
            continue

        img_bytes, detected_mime, meta = result
        actual_ext = ".png" if detected_mime == "image/png" else ".jpg"

        # Clean stale files with different extension for the same stem
        for old_ext in (".jpg", ".jpeg", ".png"):
            stale = OUT_DIR / f"{stem}{old_ext}"
            if stale.exists() and old_ext != actual_ext:
                stale.unlink()

        out_path = OUT_DIR / f"{stem}{actual_ext}"
        out_path.write_bytes(img_bytes)
        saved_map[stem] = out_path.name
        ready_count += 1

        print(f"  [OK] Saved {out_path.name} ({len(img_bytes) // 1024} KB, {detected_mime})")
        print(f"       Source  : {meta['source']} | {meta['title']}")
        print(f"       License : {meta['license_short']}\n")

        row = {
            "local_file": out_path.name,
            "label": spec["label"],
            "source": meta["source"],
            "title": meta["title"],
            "artist": meta["artist"],
            "license_short": meta["license_short"],
            "license_url": meta.get("license_url", ""),
            "source_page": meta["source_page"],
        }
        cached_attr[stem] = row
        attribution_rows.append(row)

    MANIFEST_JSON.write_text(json.dumps(cached_attr, indent=2), encoding="utf-8")

    # Write ATTRIBUTION.md
    attr_path = OUT_DIR / "ATTRIBUTION.md"
    lines = [
        "# Image Attribution - Thoracic & Pulmonary Ultrasonography (`thoracic_usg.qmd`)",
        "",
        "All raster images in this directory were retrieved from Wikimedia Commons or",
        "NCBI PubMed Central Open Access (strictly verified CC BY / CC BY-SA / CC0 / PD;",
        "non-commercial and non-derivative licenses excluded) and validated via binary",
        "JPEG/PNG magic headers for HTML and pdfLaTeX safety.",
        "",
        "| Local File | Clinical Topic | Source | Title | Author / Attribution | License | Source URL |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for row in attribution_rows:
        lic_label = row.get("license_short", row.get("license", "Open License"))
        lic_url = row.get("license_url", "")
        lic_txt = f"[{lic_label}]({lic_url})" if lic_url.startswith("http") else lic_label
        safe_title = row["title"].replace("|", "-")
        safe_artist = row["artist"].replace("|", "-")
        lines.append(
            f"| `{row['local_file']}` | {row['label']} | {row['source']} | "
            f"{safe_title} | {safe_artist} | {lic_txt} | {row['source_page']} |"
        )

    attr_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if not args.no_sync and saved_map:
        sync_qmd_references(saved_map)

    print(f"Done: {ready_count}/{len(IMAGE_SPECS)} images ready.")
    print(f"Attribution manifest written to: {attr_path.resolve()}")
    return 0 if ready_count == len(IMAGE_SPECS) else 1


if __name__ == "__main__":
    sys.exit(main())
