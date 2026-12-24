#!/usr/bin/env python3
"""
PMC Open-Access ECG Figure Downloader v2 (Pure Python 3 Stdlib)
- Preserves already-downloaded figures from pmc_manifest.json.
- Upgraded PMC HTML + /figure/ sub-page extractor with explicit diagnostics.
- Automatic Europe PMC Open-Access discovery fallback for CC-licensed ECG articles.
- Validates JPEG/PNG binary headers for safe HTML + pdfLaTeX rendering.
"""

import argparse
import html
import io
import json
import os
import re
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/*,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
OUT_DIR = os.path.join("images", "ecg", "pmc")
SNIPPET_PATH = os.path.join(OUT_DIR, "pmc_ecg_snippets.qmd")
MANIFEST_PATH = os.path.join(OUT_DIR, "pmc_manifest.json")

TARGETS = [
    {
        "key": "aslanger",
        "pmcids": ["PMC12188695", "PMC12722856"],
        "epmc_query": '("Aslanger pattern" OR "Aslanger") AND (ECG OR EKG) AND OPEN_ACCESS:Y',
        "fig_nums": [1],
        "ecg_keywords": ["aslanger", "ecg", "ekg", "lead", "elevation"],
        "section": "Section 4: OMI & STEMI Equivalents (paste after #tbl-stemi-equivalents)",
        "fig_prefix": "fig-pmc-aslanger",
        "title_hint": "Aslanger pattern (isolated STE in Lead III with precordial STD in V4-V6 and V1 > V2) indicating acute inferior OMI with concomitant multivessel disease",
    },
    {
        "key": "sa_flag",
        "pmcids": [],
        "epmc_query": '"South African flag" AND (ECG OR EKG OR electrocardiogram) AND OPEN_ACCESS:Y',
        "fig_nums": [1],
        "ecg_keywords": ["south african", "flag", "ecg", "ekg", "electrocardiogram", "avl", "lateral"],
        "section": "Section 4: OMI & STEMI Equivalents (paste after #tbl-stemi-equivalents)",
        "fig_prefix": "fig-pmc-saflag",
        "title_hint": "South African Flag sign (STE in I, aVL, and V2 with reciprocal STD in Lead III) indicative of acute high-lateral / first diagonal (D1) occlusion MI",
    },
    {
        "key": "posterior_omi",
        "pmcids": ["PMC9666745"],
        "epmc_query": '"posterior myocardial infarction" AND ("V7" OR "V8" OR "V9") AND (ECG OR electrocardiogram) AND OPEN_ACCESS:Y',
        "fig_nums": [1, 2],
        "ecg_keywords": ["posterior", "v7", "v8", "v9", "ecg", "ekg", "electrocardiogram"],
        "section": "Section 4: OMI & STEMI Equivalents (paste after #tbl-stemi-equivalents)",
        "fig_prefix": "fig-pmc-posterior",
        "title_hint": "Acute posterior occlusion MI showing anterior ST depression in V1-V3 and confirmatory ST elevation in posterior leads V7-V9",
    },
    {
        "key": "modified_sgarbossa",
        "pmcids": ["PMC9666745"],
        "epmc_query": '"modified Sgarbossa" AND ("left bundle" OR LBBB OR paced) AND (ECG OR electrocardiogram) AND OPEN_ACCESS:Y',
        "fig_nums": [1, 3],
        "ecg_keywords": ["sgarbossa", "lbbb", "paced", "ecg", "ekg", "electrocardiogram"],
        "section": "Section 4: OMI & STEMI Equivalents (paste after #tbl-stemi-equivalents)",
        "fig_prefix": "fig-pmc-sgarbossa",
        "title_hint": "Acute occlusion MI in left bundle branch block / ventricular-paced rhythm fulfilling Smith-Modified Sgarbossa criteria (ST/S ratio <= -0.25)",
    },
    {
        "key": "shark_fin",
        "pmcids": ["PMC8317974", "PMC10246928"],
        "epmc_query": '"shark fin" AND (ECG OR EKG OR electrocardiogram) AND OPEN_ACCESS:Y',
        "fig_nums": [1],
        "ecg_keywords": ["shark fin", "lambda", "ecg", "ekg", "electrocardiogram"],
        "section": "Section 8: Classic & Rarely Taught ECG Signs (paste after #tbl-classic-signs)",
        "fig_prefix": "fig-pmc-sharkfin",
        "title_hint": "Shark Fin / Lambda-wave pattern (giant triangular QRS-ST-T fusion) signaling massive transmural ischemia with extreme VF/shock risk",
    },
    {
        "key": "cerebral_t",
        "pmcids": ["PMC11041971"],
        "epmc_query": '("cerebral T waves" OR "giant inverted T waves" OR "Wellens-like") AND stroke AND (ECG OR electrocardiogram) AND OPEN_ACCESS:Y',
        "fig_nums": [1, 3],
        "ecg_keywords": ["stroke", "cerebral", "digoxin", "t wave", "ecg", "ekg", "electrocardiogram"],
        "section": "Section 6: Systemic & Toxicologic Patterns (paste after #tbl-tropical-systemic / #tbl-toxicology)",
        "fig_prefix": "fig-pmc-noncardiac",
        "title_hint": "Systemic neurogenic and toxicologic ECG patterns (giant inverted cerebral T waves in stroke / digoxin intoxication)",
    },
    {
        "key": "brugada_hyperk",
        "pmcids": ["PMC8279077", "PMC6932092"],
        "epmc_query": '"Brugada" AND "hyperkalemia" AND (ECG OR electrocardiogram) AND OPEN_ACCESS:Y',
        "fig_nums": [1, 3],
        "ecg_keywords": ["brugada", "hyperkalemia", "potassium", "ecg", "ekg", "electrocardiogram"],
        "section": "Section 6: Electrolyte Derangements (paste after #tbl-electrolytes)",
        "fig_prefix": "fig-pmc-brugada-hyperk",
        "title_hint": "Hyperkalemia-induced Type 1 Brugada phenocopy before and after electrolyte correction",
    },
    {
        "key": "dka_pseudostemi",
        "pmcids": ["PMC7182167", "PMC5267584"],
        "epmc_query": '"diabetic ketoacidosis" AND "hyperkalemia" AND "pseudo" AND STEMI AND ECG AND OPEN_ACCESS:Y',
        "fig_nums": [1],
        "ecg_keywords": ["ketoacidosis", "hyperkalemia", "stemi", "ecg", "ekg"],
        "section": "Section 6: Electrolyte Derangements (paste after #tbl-electrolytes)",
        "fig_prefix": "fig-pmc-pseudostemi",
        "title_hint": "Metabolic pseudo-STEMI pattern in diabetic ketoacidosis and hyperkalemia mimicking acute anterior myocardial infarction",
    },
]

BAD_CAP_WORDS = (
    "angiogram", "angiography", "coronary artery", "stent", "catheter",
    "echocardiogram", "echocardiography", "ct scan", "computed tomography",
    "chest radiograph", "x-ray", "mri", "histology", "biopsy", "flowchart",
)


def http_get(url, timeout=30, retries=3):
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2.5 * (attempt + 1))
                continue
            raise
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise
    raise last_err


def clean_caption(text, max_len=210):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    for ch, rep in [("[", "("), ("]", ")"), ("*", ""), ("_", " "), ("#", ""), ("$", "")]:
        text = text.replace(ch, rep)
    if len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0].rstrip(",;:-") + "."
    return text


def normalize_license(raw_text):
    t = (raw_text or "").lower()
    m = re.search(r"creativecommons\.org/licenses/([a-z\-]+)/([0-9]+(?:\.[0-9]+)?)", t)
    if m:
        return f"CC {m.group(1).upper()} {m.group(2)}", True
    if "creativecommons.org/publicdomain/zero" in t or "cc0" in t:
        return "CC0 1.0", True
    if "public domain" in t:
        return "Public Domain", True
    m2 = re.search(r"cc[\s\-]+(by(?:\-nc)?(?:\-sa|\-nd)?)\s*([0-9]+(?:\.[0-9]+)?)?", t)
    if m2:
        ver = m2.group(2) or "4.0"
        return f"CC {m2.group(1).upper()} {ver}", True
    if "creative commons attribution" in t:
        if "noncommercial" in t or "non-commercial" in t:
            if "noderivatives" in t or "no-derivatives" in t or "no modifications" in t:
                return "CC BY-NC-ND 4.0", True
            if "sharealike" in t or "share-alike" in t:
                return "CC BY-NC-SA 4.0", True
            return "CC BY-NC 4.0", True
        if "noderivatives" in t or "no-derivatives" in t:
            return "CC BY-ND 4.0", True
        if "sharealike" in t or "share-alike" in t:
            return "CC BY-SA 4.0", True
        return "CC BY 4.0", True
    return "UNKNOWN", False


def detect_raster_ext(raw_bytes):
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


def parse_fig_number(label, fallback_idx):
    m = re.search(r"(\d+)", label or "")
    return int(m.group(1)) if m else fallback_idx


def discover_epmc_pmcids(query, limit=6):
    """Cari PMCID Open-Access (CC BY / CC BY-NC / CC BY-SA) via Europe PMC REST API."""
    params = urllib.parse.urlencode({
        "query": query,
        "format": "json",
        "pageSize": str(limit),
        "resultType": "core",
    })
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?{params}"
    try:
        raw = http_get(url, timeout=25)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        out = []
        for item in data.get("resultList", {}).get("result", []):
            pmcid = item.get("pmcid")
            if pmcid and pmcid not in out:
                out.append(pmcid)
        return out
    except Exception as e:
        print(f"   [Warn Europe PMC search gagal: {e}]")
        return []


def fetch_via_oa_package(pmcid):
    """Engine A: Ambil arsip resmi PMC OA (.tar.gz)."""
    oa_url = f"https://www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi?id={pmcid}"
    xml_bytes = http_get(oa_url, timeout=20, retries=2)
    root = ET.fromstring(xml_bytes)

    if root.find(".//error") is not None:
        return None, "bukan PMC OA tgz"

    tgz_href = None
    for link in root.findall(".//link"):
        if link.attrib.get("format") == "tgz":
            tgz_href = link.attrib.get("href", "")
            break
    if not tgz_href:
        return None, "tidak ada link tgz"

    if tgz_href.startswith("ftp://"):
        tgz_href = "https://" + tgz_href[len("ftp://"):]

    tgz_bytes = http_get(tgz_href, timeout=60, retries=2)
    tf = tarfile.open(fileobj=io.BytesIO(tgz_bytes), mode="r:gz")

    members = {m.name: m for m in tf.getmembers() if m.isfile()}
    nxml_name = next((n for n in members if n.lower().endswith(".nxml")), None)
    if not nxml_name:
        return None, "nxml tidak ditemukan di tgz"

    nxml_str = tf.extractfile(members[nxml_name]).read().decode("utf-8", errors="ignore")
    doc = ET.fromstring(nxml_str)

    surname_el = doc.find(".//contrib[@contrib-type='author']//surname")
    author = (surname_el.text.strip() + " et al.") if (surname_el is not None and surname_el.text) else "Authors"
    year_el = doc.find(".//pub-date/year")
    year = year_el.text.strip() if (year_el is not None and year_el.text) else "n.d."
    journal_el = doc.find(".//journal-title")
    journal = journal_el.text.strip() if (journal_el is not None and journal_el.text) else "PMC Open Access"

    lic_chunks = []
    for lic_el in doc.findall(".//license"):
        lic_chunks.append(" ".join(lic_el.itertext()))
        lic_chunks.extend(lic_el.attrib.values())
        for ext_el in lic_el.findall(".//ext-link"):
            lic_chunks.extend(ext_el.attrib.values())
    lic_name, lic_ok = normalize_license(" ".join(lic_chunks))

    raster_members = {}
    for name in members:
        base = os.path.basename(name)
        stem, ext = os.path.splitext(base)
        if ext.lower() in (".jpg", ".jpeg", ".png"):
            raster_members[base.lower()] = name
            raster_members[stem.lower()] = name

    figures = []
    for idx, fig in enumerate(doc.findall(".//fig"), 1):
        label_el = fig.find("label")
        label = "".join(label_el.itertext()).strip() if label_el is not None else f"Figure {idx}"
        cap_el = fig.find("caption")
        cap = clean_caption(" ".join(cap_el.itertext())) if cap_el is not None else ""

        graphic_href = None
        for g in fig.findall(".//graphic"):
            for k, v in g.attrib.items():
                if k.endswith("href") and v:
                    graphic_href = os.path.basename(v)
                    break
            if graphic_href:
                break
        if not graphic_href:
            continue

        member_key = (
            raster_members.get(graphic_href.lower())
            or raster_members.get(os.path.splitext(graphic_href)[0].lower())
        )
        if not member_key:
            continue

        raw_img = tf.extractfile(members[member_key]).read()
        ext = detect_raster_ext(raw_img)
        if not ext:
            continue

        figures.append({
            "num": parse_fig_number(label, idx),
            "label": label,
            "caption": cap,
            "bytes": raw_img,
            "ext": ext,
        })

    if not figures:
        return None, "0 gambar raster di tgz"

    return {
        "pmcid": pmcid,
        "author": author,
        "year": year,
        "journal": journal,
        "license": lic_name,
        "license_ok": lic_ok,
        "figures": figures,
        "method": "PMC OA tgz",
    }, "ok"


def extract_img_urls_from_html(snippet, base_url):
    """Temukan URL gambar penuh (cdn.ncbi.nlm.nih.gov atau /pmc/blobs/ atau /bin/)."""
    raw_urls = re.findall(
        r'(?:src|data-src|href)=["\']([^"\']+(?:\.(?:jpg|jpeg|png)|/pmc/blobs/[^"\']+))["\']',
        snippet,
        flags=re.IGNORECASE,
    )
    cleaned = []
    for u in raw_urls:
        u = html.unescape(u).strip()
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = urllib.parse.urljoin(base_url, u)
        ul = u.lower()
        # Abaikan ikon/logo PMC atau thumbnail kecil bila ada versi penuh
        if any(skip in ul for skip in ("favicon", "logo", "icon", "sprite", "banner", ".svg")):
            continue
        if "ncbi.nlm.nih.gov" in ul or "/blobs/" in ul:
            if u not in cleaned:
                cleaned.append(u)
    if not cleaned:
        return None
    full = [u for u in cleaned if ".th." not in u.lower() and "thumb" not in u.lower()]
    return full[0] if full else cleaned[0]


def fetch_via_pmc_html(pmcid):
    """Engine B: Parser halaman HTML PMC + fallback ke sub-halaman /figure/.../."""
    page_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
    page_html = http_get(page_url, timeout=30, retries=3).decode("utf-8", errors="ignore")

    def meta_val(name):
        m = re.search(
            r'<meta\s+[^>]*name=["\']' + re.escape(name) + r'["\'][^>]*content=["\']([^"\']+)["\']',
            page_html,
            re.IGNORECASE,
        )
        return html.unescape(m.group(1)).strip() if m else ""

    raw_author = meta_val("citation_author")
    if raw_author:
        surname = raw_author.split(",")[0].strip() if "," in raw_author else raw_author.split()[-1].strip()
        author = f"{surname} et al."
    else:
        author = "Authors"

    raw_date = meta_val("citation_publication_date") or meta_val("citation_date")
    m_yr = re.search(r"(\d{4})", raw_date)
    year = m_yr.group(1) if m_yr else "n.d."
    journal = meta_val("citation_journal_title") or "PMC Open Access"

    lic_name, lic_ok = normalize_license(page_html)

    # Cari semua blok figur (<figure> maupun <section class="fig...">)
    fig_blocks = re.findall(r"<figure\b[^>]*>.*?</figure>", page_html, flags=re.IGNORECASE | re.DOTALL)
    if not fig_blocks:
        fig_blocks = re.findall(
            r'<section\b[^>]*class="[^"]*\bfig\b[^"]*"[^>]*>.*?</section>',
            page_html,
            flags=re.IGNORECASE | re.DOTALL,
        )

    figures = []
    seen_urls = set()

    for idx, blk in enumerate(fig_blocks, 1):
        img_url = extract_img_urls_from_html(blk, page_url)

        # Jika belum ketemu di blok utama, ikuti tautan sub-halaman /figure/.../
        if not img_url:
            m_figpage = re.search(r'href=["\']([^"\']*/figure/[^"\']+)["\']', blk, flags=re.IGNORECASE)
            if m_figpage:
                sub_url = urllib.parse.urljoin(page_url, html.unescape(m_figpage.group(1)))
                try:
                    sub_html = http_get(sub_url, timeout=20, retries=2).decode("utf-8", errors="ignore")
                    img_url = extract_img_urls_from_html(sub_html, sub_url)
                    time.sleep(0.4)
                except Exception:
                    pass

        if not img_url or img_url in seen_urls:
            continue
        seen_urls.add(img_url)

        m_lbl = re.search(r"(?:Figure|Fig\.?)\s*\d+", blk, flags=re.IGNORECASE)
        label = m_lbl.group(0) if m_lbl else f"Figure {idx}"

        m_cap = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", blk, flags=re.IGNORECASE | re.DOTALL)
        cap = clean_caption(m_cap.group(1)) if m_cap else clean_caption(blk, 180)

        figures.append({
            "num": parse_fig_number(label, idx),
            "label": label,
            "caption": cap,
            "url": img_url,
        })

    # Fallback global: cari tautan /figure/ di seluruh halaman jika tag <figure> tidak ada
    if not figures:
        fig_links = re.findall(r'href=["\']([^"\']*/articles/' + re.escape(pmcid) + r'/figure/[^"\']+)["\']', page_html, flags=re.IGNORECASE)
        uniq_links = []
        for fl in fig_links:
            full_fl = urllib.parse.urljoin(page_url, html.unescape(fl))
            if full_fl not in uniq_links:
                uniq_links.append(full_fl)
        for idx, sub_url in enumerate(uniq_links[:6], 1):
            try:
                sub_html = http_get(sub_url, timeout=20, retries=2).decode("utf-8", errors="ignore")
                img_url = extract_img_urls_from_html(sub_html, sub_url)
                if not img_url or img_url in seen_urls:
                    continue
                seen_urls.add(img_url)
                m_lbl = re.search(r"(?:Figure|Fig\.?)\s*\d+", sub_html, flags=re.IGNORECASE)
                label = m_lbl.group(0) if m_lbl else f"Figure {idx}"
                m_cap = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", sub_html, flags=re.IGNORECASE | re.DOTALL)
                cap = clean_caption(m_cap.group(1)) if m_cap else ""
                figures.append({
                    "num": parse_fig_number(label, idx),
                    "label": label,
                    "caption": cap,
                    "url": img_url,
                })
                time.sleep(0.5)
            except Exception:
                continue

    if not figures:
        return None, "0 figur terdeteksi di HTML PMC"

    return {
        "pmcid": pmcid,
        "author": author,
        "year": year,
        "journal": journal,
        "license": lic_name,
        "license_ok": lic_ok,
        "figures": figures,
        "method": "PMC HTML",
    }, "ok"


def fetch_article(pmcid):
    reasons = []
    try:
        res, msg = fetch_via_oa_package(pmcid)
        if res:
            return res, "ok"
        reasons.append(f"OA:{msg}")
    except Exception as e:
        reasons.append(f"OA:{type(e).__name__}({e})")

    try:
        res, msg = fetch_via_pmc_html(pmcid)
        if res:
            return res, "ok"
        reasons.append(f"HTML:{msg}")
    except Exception as e:
        reasons.append(f"HTML:{type(e).__name__}({e})")

    return None, "; ".join(reasons)


def pick_best_figures(figures, wanted_nums, ecg_keywords, max_count):
    """Prioritaskan figur yang caption-nya menyebut EKG dan bukan angiogram/CT."""
    def is_ecg_fig(f):
        c = (f.get("caption") or "").lower()
        if any(b in c for b in BAD_CAP_WORDS) and not any(k in c for k in ("ecg", "ekg", "electrocardiogram")):
            return False
        return any(k in c for k in ecg_keywords)

    ecg_only = [f for f in figures if is_ecg_fig(f)]
    pool = ecg_only if ecg_only else figures

    by_num = [f for f in pool if f["num"] in wanted_nums]
    if by_num:
        return by_num[:max_count]
    return pool[:max_count]


def save_figure(out_stem, fig):
    if "bytes" in fig:
        raw = fig["bytes"]
        ext = fig["ext"]
    else:
        raw = http_get(fig["url"], timeout=30, retries=3)
        ext = detect_raster_ext(raw)
        if not ext:
            raise ValueError("Unduhan bukan PNG/JPEG valid.")

    for old_ext in ("jpg", "png"):
        old_p = os.path.join(OUT_DIR, f"{out_stem}.{old_ext}")
        if os.path.exists(old_p):
            os.remove(old_p)

    rel_path = f"images/ecg/pmc/{out_stem}.{ext}"
    with open(rel_path, "wb") as f:
        f.write(raw)
    return rel_path, len(raw)


def write_snippets(records, out_file=SNIPPET_PATH):
    by_sec = {}
    for rec in records:
        if not os.path.exists(rec["file"]):
            continue
        by_sec.setdefault(rec["section"], []).append(rec)

    lines = [
        "<!-- Auto-generated PMC Open-Access ECG Figure Snippets for electrocardiography.qmd -->",
        "<!-- IMPORTANT: Keep CC BY-NC-ND figures unmodified (no cropping/re-annotation). -->",
        "",
    ]
    for sec, items in by_sec.items():
        lines.append("<!-- ====================================================================== -->")
        lines.append(f"<!-- {sec} -->")
        lines.append("<!-- ====================================================================== -->")
        lines.append("")

        use_grid = len(items) >= 2
        if use_grid:
            lines.append("::: {layout-ncol=2}")
        for it in items:
            lic = it["license"].rstrip(".")
            nd_note = "; reproduced unmodified for non-commercial education" if "ND" in lic else ""
            cap_body = it["caption"] or it["title_hint"]
            src = f"{it['author']} ({it['year']}), {it['pmcid']} ({lic}{nd_note})."
            width_attr = "" if use_grid else ' width="85%"'
            lines.append(
                f"![{cap_body} Source: {src}]({it['file']}){{#{it['fig_id']}{width_attr}}}"
            )
            lines.append("")
        if use_grid:
            lines.append(":::")
            lines.append("")

    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description="Download Open-Access ECG figures from PMC (v2)")
    parser.add_argument("--pmcid", help="Ekstrak semua gambar dari 1 artikel PMC (mis. PMC11041971)")
    parser.add_argument("--force", action="store_true", help="Unduh ulang semua target walau sudah ada")
    parser.add_argument("--allow-unknown-license", action="store_true", help="Izinkan lisensi belum terdeteksi otomatis")
    args = parser.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)

    # Mode 1 artikel khusus
    if args.pmcid:
        pmcid = args.pmcid.strip().upper()
        if not pmcid.startswith("PMC"):
            pmcid = "PMC" + pmcid
        print(f"Mengambil artikel {pmcid} ...")
        art, msg = fetch_article(pmcid)
        if not art:
            sys.exit(f"GAGAL ({msg})")
        print(f"Metadata : {art['author']} ({art['year']}) | {art['journal']} | {art['method']}")
        print(f"Lisensi  : {art['license']} (Verified CC/PD: {art['license_ok']})")
        if not art["license_ok"] and not args.allow_unknown_license:
            sys.exit("DIBATALKAN: Lisensi CC/Public Domain tidak terverifikasi.")

        custom_recs = []
        for fig in art["figures"]:
            stem = f"{pmcid.lower()}_fig{fig['num']}"
            rel_path, nbytes = save_figure(stem, fig)
            print(f"  OK -> {rel_path} ({nbytes:,} B) | {fig['label']}")
            custom_recs.append({
                "key": pmcid.lower(),
                "section": f"Custom PMC Extract: {pmcid}",
                "fig_id": f"fig-{stem.replace('_', '-')}",
                "file": rel_path,
                "caption": fig["caption"] or f"{pmcid} {fig['label']}.",
                "title_hint": fig["label"],
                "author": art["author"],
                "year": art["year"],
                "pmcid": pmcid,
                "license": art["license"],
            })

        out_custom = os.path.join(OUT_DIR, f"{pmcid.lower()}_snippets.qmd")
        write_snippets(custom_recs, out_file=out_custom)
        print(f"\nSnippet Quarto tersimpan di: {out_custom}")
        return

    # Muat manifest lama agar 3 gambar yang sudah berhasil tidak diunduh ulang
    existing_by_key = {}
    if os.path.exists(MANIFEST_PATH) and not args.force:
        try:
            with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                old_list = json.load(f)
            if isinstance(old_list, list):
                for r in old_list:
                    fp = (r.get("file") or "").replace("\\", "/")
                    if fp and os.path.exists(fp):
                        r["file"] = fp
                        r["license"] = (r.get("license") or "").rstrip(".")
                        existing_by_key.setdefault(r.get("key"), []).append(r)
        except Exception:
            pass

    final_records = []
    failed_keys = []

    for idx, target in enumerate(TARGETS, 1):
        key = target["key"]
        if key in existing_by_key and not args.force:
            recs = existing_by_key[key]
            print(f"[{idx}/{len(TARGETS)}] SKIP (sudah ada): {key} -> {len(recs)} gambar")
            final_records.extend(recs)
            continue

        print(f"[{idx}/{len(TARGETS)}] Target: {key} ...")
        pmcid_queue = list(target["pmcids"])

        # Tambahkan hasil pencarian otomatis Europe PMC Open Access sebagai cadangan/utama
        discovered = discover_epmc_pmcids(target["epmc_query"], limit=6)
        for d in discovered:
            if d not in pmcid_queue:
                pmcid_queue.append(d)

        if not pmcid_queue:
            print("   GAGAL: Tidak ada kandidat PMCID ditemukan.")
            failed_keys.append(key)
            continue

        success_this = False
        for pmcid in pmcid_queue:
            print(f"   -> Cek {pmcid} ... ", end="", flush=True)
            art, msg = fetch_article(pmcid)
            if not art:
                print(f"gagal ({msg})")
                time.sleep(0.8)
                continue

            print(f"{art['method']} | {art['license']} | {len(art['figures'])} figur")
            if not art["license_ok"] and not args.allow_unknown_license:
                print("      SKIP: bukan lisensi CC / Public Domain.")
                time.sleep(0.6)
                continue

            max_figs = len(target["fig_nums"])
            picked_figs = pick_best_figures(
                art["figures"], target["fig_nums"], target["ecg_keywords"], max_figs
            )

            saved_here = 0
            for fig in picked_figs:
                stem = f"pmc_{key}_fig{fig['num']}"
                try:
                    rel_path, nbytes = save_figure(stem, fig)
                    print(f"      OK -> {rel_path} ({nbytes:,} B) [{fig['label']}]")
                    final_records.append({
                        "key": key,
                        "section": target["section"],
                        "fig_id": f"{target['fig_prefix']}-f{fig['num']}",
                        "file": rel_path,
                        "caption": fig["caption"],
                        "title_hint": target["title_hint"],
                        "author": art["author"],
                        "year": art["year"],
                        "pmcid": pmcid,
                        "license": art["license"],
                    })
                    saved_here += 1
                except Exception as e:
                    print(f"      WARN simpan {fig['label']}: {e}")

            if saved_here > 0:
                success_this = True
                time.sleep(1.0)
                break
            time.sleep(0.8)

        if not success_this:
            failed_keys.append(key)

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(final_records, f, indent=2)
    write_snippets(final_records)

    print("\n============================================================")
    print(f"Selesai! Total gambar PMC siap pakai: {len(final_records)}")
    if failed_keys:
        print(f"Masih gagal: {', '.join(failed_keys)}")
    print(f"Snippet Quarto terbaru: {SNIPPET_PATH}")
    print("============================================================")


if __name__ == "__main__":
    main()
