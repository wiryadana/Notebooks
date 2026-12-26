#!/usr/bin/env python3
"""
Pure Python 3 downloader for verified open-licensed (CC0 / CC-BY / CC-BY-SA / PD)
illustrations covering all multimodal volume-status parameters (excluding B-lines & IVC),
plus an alternative fluid-compartments diagram.

Sources:
  - Koratala et al. (2024), Decoding VExUS, The Ultrasound Journal (PMC11576717, CC BY 4.0)
  - Open-Access PMC / MDPI articles with automated CC-BY license verification
  - Wikimedia Commons API (strict image MIME only; blocks .pdf/.ogv/.webm)

Usage on Windows cmd.exe:
    python3 download_all_volume_params.py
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
    "WiryadanaNotebookQuartoBot/4.0 "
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
    "title page", "newspaper", "museum", "statue",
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
            headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        )
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 503):
                wait = int(e.headers.get("Retry-After", "0") or 0) or (2 * (attempt + 1))
                print(f"      [WAIT] HTTP {e.code} -> retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise
        except Exception as e:
            last_err = e
            time.sleep(1.2)
    raise last_err if last_err else RuntimeError("HTTP request failed")


def http_get_json(params: dict) -> dict:
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    return json.loads(http_get(url, timeout=30).decode("utf-8"))


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").replace("\n", " ").strip()


def is_open_license(license_name: str) -> bool:
    low = (license_name or "").lower()
    if any(b in low for b in ("by-nc", "-nc", "non-commercial", "by-nd", "-nd", "fair use", "copyrighted")):
        return False
    return any(tok in low for tok in ALLOWED_LICENSE_TOKENS)


def page_has_cc_by_license(html: str) -> bool:
    low = html.lower()
    if "creativecommons.org/licenses/by-nc" in low or "creativecommons.org/licenses/by-nd" in low:
        return False
    return (
        "creativecommons.org/licenses/by/4.0" in low
        or "creativecommons.org/licenses/by/3.0" in low
        or "creativecommons.org/licenses/by/2.0" in low
        or "creative commons attribution 4.0" in low
    )


def detect_raster_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def save_image(stem: str, data: bytes) -> Optional[str]:
    ext = detect_raster_ext(data)
    if not ext or len(data) < 8_000:
        return None
    out_path = OUT_DIR / f"{stem}{ext}"
    out_path.write_bytes(data)
    return out_path.name


# ---------------------------------------------------------------------------
# 1. Direct SpringerOpen / PMC Open-Access Figure Downloader (CC BY 4.0)
# ---------------------------------------------------------------------------
def download_springer_fig(
    stem: str,
    doi_path: str,
    fig_id: str,
    article_url: str,
    attribution: str,
    pmc_fallback_url: str = "",
) -> Optional[dict]:
    """
    Downloads a specific high-res figure (e.g., Fig12, Fig20, Fig28, Fig31)
    from a verified CC BY 4.0 SpringerOpen / BioMed Central article.
    """
    # Direct Springer Nature CDN candidates (art%3A10.1186%2F...)
    doi_encoded = urllib.parse.quote(doi_path, safe="")
    # e.g. s13089-024-00396-z -> 13089_2024_396
    m = re.search(r"s(\d+)-(\d+)-0*(\d+)-", doi_path)
    direct_urls: list[str] = []
    if m:
        j_id, yr_short, art_num = m.group(1), m.group(2), m.group(3)
        yr_full = f"20{yr_short}" if len(yr_short) == 2 else yr_short
        obj_prefix = f"{j_id}_{yr_full}_{art_num}_{fig_id}_HTML"
        for ext in ("png", "jpg"):
            direct_urls.append(
                f"https://media.springernature.com/full/springer-static/image/"
                f"art%3A{doi_encoded}/MediaObjects/{obj_prefix}.{ext}"
            )
            direct_urls.append(
                f"https://media.springernature.com/lw685/springer-static/image/"
                f"art%3A{doi_encoded}/MediaObjects/{obj_prefix}.{ext}"
            )

    for u in direct_urls:
        try:
            raw = http_get(u, timeout=35, retries=2)
            saved = save_image(stem, raw)
            if saved:
                return {
                    "saved_as": saved,
                    "title": f"{fig_id} ({u.split('/')[-1]})",
                    "artist": attribution,
                    "license": "CC BY 4.0",
                    "source_url": article_url,
                }
        except Exception:
            continue

    # Fallback: parse HTML from SpringerOpen or PMC page (with CC-BY check)
    for page_url in (article_url, pmc_fallback_url):
        if not page_url:
            continue
        try:
            html = http_get(page_url, timeout=35, retries=2).decode("utf-8", errors="ignore")
        except Exception:
            continue
        if not page_has_cc_by_license(html):
            print(f"      [SKIP] License check did not confirm CC BY on {page_url}")
            continue
        patterns = [
            rf'(?:https?:)?//media\.springernature\.com/[^"\'\s<>]*{fig_id}[^"\'\s<>]*\.(?:png|jpg|jpeg)',
            rf'https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^"\'\s<>]*{fig_id}[^"\'\s<>]*\.(?:png|jpg|jpeg)',
        ]
        for pat in patterns:
            for found_url in re.findall(pat, html, flags=re.IGNORECASE):
                found_url = found_url.replace("/lw685/", "/full/")
                try:
                    raw = http_get(found_url, timeout=35, retries=2)
                    saved = save_image(stem, raw)
                    if saved:
                        return {
                            "saved_as": saved,
                            "title": f"{fig_id} ({found_url.split('/')[-1]})",
                            "artist": attribution,
                            "license": "CC BY 4.0",
                            "source_url": page_url,
                        }
                except Exception:
                    continue
    return None


def download_pmc_verified_fig(
    stem: str,
    pmc_url: str,
    fig_tokens: tuple[str, ...],
    attribution: str,
) -> Optional[dict]:
    """Downloads a figure from a PMC article ONLY if the page explicitly declares CC BY."""
    try:
        html = http_get(pmc_url, timeout=35, retries=2).decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"      [ERR] PMC fetch failed ({pmc_url}): {e}")
        return None

    if not page_has_cc_by_license(html):
        print(f"      [SKIP] {pmc_url} is not confirmed CC BY (commercial-safe).")
        return None

    urls = re.findall(
        r'https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^"\'\s<>]+?\.(?:jpg|jpeg|png)',
        html,
        flags=re.IGNORECASE,
    )
    if not urls:
        return None

    ranked = sorted(
        list(dict.fromkeys(urls)),
        key=lambda u: sum(2 for t in fig_tokens if t.lower() in u.lower()),
        reverse=True,
    )
    for u in ranked[:5]:
        try:
            raw = http_get(u, timeout=35, retries=2)
            saved = save_image(stem, raw)
            if saved:
                return {
                    "saved_as": saved,
                    "title": u.split("/")[-1],
                    "artist": attribution,
                    "license": "CC BY 4.0",
                    "source_url": pmc_url,
                }
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# 2. Wikimedia Commons API Downloader (Strict Image + Open License Filter)
# ---------------------------------------------------------------------------
def search_commons(query: str, limit: int = 15) -> list[str]:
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
        if not any(h["title"].lower().endswith(ext) for ext in BLOCKED_EXTENSIONS)
    ]


def query_commons_info(titles: list[str], width: int = 1200) -> list[dict]:
    if not titles:
        return []
    data = http_get_json(
        {
            "action": "query",
            "format": "json",
            "titles": "|".join(titles[:20]),
            "prop": "imageinfo",
            "iiprop": "url|mime|size|extmetadata",
            "iiurlwidth": str(width),
        }
    )
    results = []
    for page in data.get("query", {}).get("pages", {}).values():
        if "missing" in page or "imageinfo" not in page:
            continue
        title = page.get("title", "")
        if any(title.lower().endswith(ext) for ext in BLOCKED_EXTENSIONS):
            continue
        info = page["imageinfo"][0]
        orig_mime = (info.get("mime") or "").lower()
        if orig_mime not in ALLOWED_ORIG_MIMES:
            continue
        w, h = int(info.get("width") or 0), int(info.get("height") or 0)
        if orig_mime != "image/svg+xml" and (w < 260 or h < 160):
            continue
        meta = info.get("extmetadata", {})
        lic = strip_html(meta.get("LicenseShortName", {}).get("value", ""))
        if not is_open_license(lic):
            continue
        desc = strip_html(meta.get("ImageDescription", {}).get("value", ""))
        cats = strip_html(meta.get("Categories", {}).get("value", ""))
        combined = f"{title} {desc} {cats}".lower()
        if any(bad in combined for bad in BLOCKED_KEYWORDS):
            continue
        dl_url = info.get("thumburl") if orig_mime == "image/svg+xml" else (info.get("url") or info.get("thumburl"))
        if not dl_url:
            continue
        results.append(
            {
                "title": title,
                "url": dl_url,
                "fallback_url": info.get("thumburl") or info.get("url") or "",
                "description_url": info.get("descriptionurl", ""),
                "license": lic,
                "artist": strip_html(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons contributor",
                "combined": combined,
            }
        )
    return results


def download_from_commons(
    stem: str,
    preferred_titles: list[str],
    search_queries: list[str],
    must_match_any: tuple[str, ...],
) -> Optional[dict]:
    candidates = query_commons_info(preferred_titles)
    if not candidates:
        found: list[str] = []
        for q in search_queries:
            try:
                for t in search_commons(q, limit=14):
                    if t not in found:
                        found.append(t)
            except Exception:
                continue
            time.sleep(0.4)
            if len(found) >= 24:
                break
        if found:
            raw_cands = query_commons_info(found)
            scored = []
            for c in raw_cands:
                t_low = c["title"].lower()
                sc = sum(4 if kw in t_low else (2 if kw in c["combined"] else 0) for kw in must_match_any)
                if sc >= 2:
                    scored.append((sc, c))
            scored.sort(key=lambda x: x[0], reverse=True)
            candidates = [c for _, c in scored]

    for cand in candidates[:8]:
        for u in (cand["url"], cand["fallback_url"]):
            if not u:
                continue
            try:
                raw = http_get(u, timeout=35, retries=2)
                saved = save_image(stem, raw)
                if saved:
                    return {
                        "saved_as": saved,
                        "title": cand["title"],
                        "artist": cand["artist"],
                        "license": cand["license"],
                        "source_url": cand["description_url"] or u,
                    }
            except Exception:
                continue
        time.sleep(0.4)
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
    missing: list[str] = []

    print(f"Downloading multimodal volume-status figures into:\n  {OUT_DIR.resolve()}\n")

    # =========================================================================
    # A. VExUS Doppler Waveforms & Grading Overview (Koratala 2024, CC BY 4.0)
    # =========================================================================
    vexus_article = "https://theultrasoundjournal.springeropen.com/articles/10.1186/s13089-024-00396-z"
    vexus_pmc = "https://pmc.ncbi.nlm.nih.gov/articles/PMC11576717/"
    vexus_attr = "Koratala et al. (2024), Decoding VExUS, The Ultrasound Journal"

    vexus_jobs = [
        ("vexus_hepatic_vein", "Fig12", "Hepatic Vein Doppler + ECG (A, S, V, D waves)"),
        ("vexus_portal_vein", "Fig20", "Portal Vein Pulsed-Wave Doppler"),
        ("vexus_intrarenal_vein", "Fig28", "Intrarenal Interlobar Vein Doppler"),
        ("vexus_grading_overview", "Fig31", "Integrated VExUS Grading System (Grades 0-3)"),
    ]

    for stem, fig_id, label in vexus_jobs:
        print(f"-> {stem} [{label}] ...")
        res = download_springer_fig(
            stem=stem,
            doi_path="10.1186/s13089-024-00396-z",
            fig_id=fig_id,
            article_url=vexus_article,
            attribution=vexus_attr,
            pmc_fallback_url=vexus_pmc,
        )
        if res:
            print(f"   [OK] {res['saved_as']} <- {res['title']} ({res['license']})")
            added.append(res)
        else:
            print(f"   [MISS] {stem}")
            missing.append(stem)
        time.sleep(0.4)

    # =========================================================================
    # B. Alternative Fluid Compartments / Capillary Filtration (Wikimedia)
    # =========================================================================
    print("\n-> fluid_compartments [Alternative: OpenStax/Wikimedia Fluid Compartments or Starling] ...")
    res_fc = download_from_commons(
        stem="fluid_compartments",
        preferred_titles=[
            "File:2601 Fluid Compartments in the Human Body.jpg",
            "File:2602 Water Content of the Body's Organs and Tissues.jpg",
            "File:2603 Fluid Compartments in the Human Body.jpg",
            "File:Cellular fluid content.svg",
            "File:2108 Capillary Exchange.jpg",
            "File:Starling equation.svg",
        ],
        search_queries=[
            "Capillary Exchange OpenStax",
            "intracellular fluid extracellular fluid",
            "body water interstitial plasma",
            "Starling filtration capillary",
        ],
        must_match_any=("fluid", "water", "compartment", "capillary", "intracellular", "extracellular", "starling"),
    )
    if res_fc:
        print(f"   [OK] {res_fc['saved_as']} <- {res_fc['title']} ({res_fc['license']})")
        added.append(res_fc)
    else:
        print("   [MISS] fluid_compartments (use the native R Quarto chunk provided!)")
        missing.append("fluid_compartments")

    # =========================================================================
    # C. PLR + Outflow Tract VTI (PMC11947389 CC-BY check -> Wikimedia fallback)
    # =========================================================================
    print("\n-> plr_outflow_vti [PLR + Outflow Tract Doppler VTI] ...")
    res_plr = download_pmc_verified_fig(
        stem="plr_outflow_vti",
        pmc_url="https://pmc.ncbi.nlm.nih.gov/articles/PMC11947389/",
        fig_tokens=("Fig2", "Fig3", "vti", "rvot"),
        attribution="Cheong et al., Passive leg raising RVOT-VTI (PMC11947389)",
    )
    if not res_plr:
        res_plr = download_from_commons(
            stem="plr_outflow_vti",
            preferred_titles=[
                "File:LVOT VTI.png",
                "File:Passive leg raise.png",
                "File:Velocity time integral.png",
            ],
            search_queries=[
                "LVOT VTI Doppler",
                "passive leg raising",
                "aortic velocity time integral echocardiography",
            ],
            must_match_any=("vti", "lvot", "passive leg", "doppler", "echocardiography", "outflow"),
        )
    if res_plr:
        print(f"   [OK] {res_plr['saved_as']} <- {res_plr['title']} ({res_plr['license']})")
        added.append(res_plr)
    else:
        print("   [MISS] plr_outflow_vti")
        missing.append("plr_outflow_vti")

    # =========================================================================
    # D. BIVA RXc Graph / Bioimpedance (PMC4531396 CC BY 4.0 -> Wikimedia)
    # =========================================================================
    print("\n-> biva_rxc_graph [Bioelectrical Impedance Vector Analysis] ...")
    res_biva = download_pmc_verified_fig(
        stem="biva_rxc_graph",
        pmc_url="https://pmc.ncbi.nlm.nih.gov/articles/PMC4531396/",
        fig_tokens=("Fig1", "Fig2", "rxc", "biva"),
        attribution="Jones et al. (2015), BIVA in critically ill patients, Critical Care (PMC4531396)",
    )
    if not res_biva:
        res_biva = download_from_commons(
            stem="biva_rxc_graph",
            preferred_titles=[
                "File:Bioelectrical impedance vector analysis.png",
                "File:RXc graph.png",
                "File:Bioimpedance.svg",
            ],
            search_queries=[
                "bioelectrical impedance vector",
                "bioelectrical impedance analysis",
                "bioimpedance phase angle",
            ],
            must_match_any=("impedance", "bioimpedance", "biva", "reactance", "phase angle"),
        )
    if res_biva:
        print(f"   [OK] {res_biva['saved_as']} <- {res_biva['title']} ({res_biva['license']})")
        added.append(res_biva)
    else:
        print("   [MISS] biva_rxc_graph")
        missing.append("biva_rxc_graph")

    # =========================================================================
    # E. Wikimedia Commons Clinical & Waveform Parameters
    # =========================================================================
    commons_jobs = [
        (
            "jvp_waveform",
            [
                "File:Jugular venous pulse.svg",
                "File:JVP waveform.svg",
                "File:Wiggers Diagram 2.svg",
                "File:Wiggers Diagram.svg",
            ],
            ["jugular venous pulse waveform", "Wiggers diagram venous pressure", "jugular venous pressure"],
            ("jugular", "venous", "jvp", "wiggers", "atrial pressure"),
        ),
        (
            "pitting_edema",
            [
                "File:Combinpedal.jpg",
                "File:Pitting edema.jpg",
                "File:Pitting oedema.jpg",
            ],
            ["pitting edema leg", "pedal edema pitting", "pitting oedema"],
            ("pitting", "edema", "oedema", "pedal"),
        ),
        (
            "cxr_pulmonary_edema",
            [
                "File:Kerley B lines.jpg",
                "File:Congestive heart failure chest X-ray.jpg",
                "File:Acute pulmonary edema chest X-ray.jpg",
                "File:Pulmonary edema.jpg",
            ],
            ["Kerley B lines chest", "pulmonary edema chest X-ray", "congestive heart failure chest radiograph"],
            ("kerley", "pulmonary edema", "congestion", "heart failure", "x-ray", "radiograph"),
        ),
        (
            "arterial_ppv_waveform",
            [
                "File:Arterial blood pressure waveform.svg",
                "File:Pulse pressure.svg",
                "File:Blood pressure waveform.png",
            ],
            ["pulse pressure variation arterial", "arterial pressure waveform", "systolic diastolic pulse pressure"],
            ("pulse pressure", "arterial", "waveform", "systolic", "pressure"),
        ),
        (
            "dengue_gb_edema",
            [
                "File:Gallbladder wall thickening ultrasound.jpg",
                "File:Dengue gallbladder ultrasound.jpg",
                "File:Pleural effusion ultrasound.jpg",
            ],
            ["gallbladder wall thickening ultrasound", "dengue ultrasound gallbladder", "pleural effusion ultrasound"],
            ("gallbladder", "wall thickening", "dengue", "pleural effusion", "ultrasound"),
        ),
    ]

    for stem, pref, queries, kw in commons_jobs:
        print(f"\n-> {stem} ...")
        res = download_from_commons(stem, pref, queries, kw)
        if res:
            print(f"   [OK] {res['saved_as']} <- {res['title']} ({res['license']})")
            added.append(res)
        else:
            print(f"   [MISS] {stem}")
            missing.append(stem)
        time.sleep(0.5)

    if added:
        update_attribution_manifest(added)
        print(f"\nAttribution manifest updated (preserving existing files): {OUT_DIR / 'ATTRIBUTION.md'}")

    print("\n--- SUMMARY ---")
    print(f"Downloaded: {len(added)} figure(s)")
    if missing:
        print("Missing   :", ", ".join(missing))
    print("Inspect images/volume/ visually and match file extensions (.png vs .jpg) in your .qmd before quarto render.")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
