#!/usr/bin/env python3
"""
PMC Open-Access ECG Figure Downloader & Quarto Snippet Generator
- Pure Python 3 standard library (no pip install, no Git Bash required).
- Automatically checks Creative Commons / Public Domain license before saving.
- Validates JPEG/PNG magic bytes so pdfLaTeX builds never break.
- Supports both curated ECG targets and custom --pmcid PMCxxxxxxx extraction.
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
import urllib.request
import xml.etree.ElementTree as ET

UA = (
    "Mozilla/5.0 (compatible; TheWiryadanaNotebook/1.2; "
    "+https://github.com/wiryadana/the_wiryadana_notebooks)"
)
OUT_DIR = os.path.join("images", "ecg", "pmc")
SNIPPET_PATH = os.path.join(OUT_DIR, "pmc_ecg_snippets.qmd")
MANIFEST_PATH = os.path.join(OUT_DIR, "pmc_manifest.json")

# Kurasi paket gambar EKG berdaya guna tinggi yang melengkapi atlas Wikimedia
TARGETS = [
    {
        "key": "aslanger",
        "pmcids": ["PMC12188695", "PMC12722856"],
        "fig_nums": [1],
        "section": "Section 4: OMI & STEMI Equivalents (paste after #tbl-stemi-equivalents)",
        "fig_prefix": "fig-pmc-aslanger",
        "title_hint": "Aslanger pattern (isolated STE in Lead III with precordial STD in V4-V6 and V1 > V2) indicating acute inferior OMI with concomitant multivessel disease",
    },
    {
        "key": "sa_flag",
        "pmcids": ["PMC12040377", "PMC12681995"],
        "fig_nums": [1],
        "section": "Section 4: OMI & STEMI Equivalents (paste after #tbl-stemi-equivalents)",
        "fig_prefix": "fig-pmc-saflag",
        "title_hint": "South African Flag sign (STE in I, aVL, and V2 with reciprocal STD in Lead III) indicative of acute high-lateral / first diagonal (D1) occlusion MI",
    },
    {
        "key": "posterior_sgarbossa",
        "pmcids": ["PMC9666745"],
        "fig_nums": [1, 2, 3],
        "section": "Section 4: OMI & STEMI Equivalents (paste after #tbl-stemi-equivalents)",
        "fig_prefix": "fig-pmc-omi-critical",
        "title_hint": "High-risk OMI equivalents (Posterior MI with V7-V9, LMCA/aVR pattern, and Smith-Modified Sgarbossa criteria)",
    },
    {
        "key": "shark_fin",
        "pmcids": ["PMC8317974", "PMC10246928"],
        "fig_nums": [1],
        "section": "Section 8: Classic & Rarely Taught ECG Signs (paste after #tbl-classic-signs)",
        "fig_prefix": "fig-pmc-sharkfin",
        "title_hint": "Shark Fin / Lambda-wave pattern (giant triangular QRS-ST-T fusion) signaling massive transmural ischemia with extreme VF/shock risk",
    },
    {
        "key": "cerebral_t",
        "pmcids": ["PMC11041971"],
        "fig_nums": [1, 3],
        "section": "Section 6: Systemic & Toxicologic Patterns (paste after #tbl-tropical-systemic / #tbl-toxicology)",
        "fig_prefix": "fig-pmc-noncardiac",
        "title_hint": "Non-cardiac and drug-induced ECG patterns (Fig. 1: giant inverted cerebral T waves in stroke; Fig. 3: digoxin intoxication)",
    },
    {
        "key": "brugada_hyperk",
        "pmcids": ["PMC8279077", "PMC6932092"],
        "fig_nums": [1, 3],
        "section": "Section 6: Electrolyte Derangements (paste after #tbl-electrolytes)",
        "fig_prefix": "fig-pmc-brugada-hyperk",
        "title_hint": "Hyperkalemia-induced Type 1 Brugada phenocopy before and after electrolyte correction",
    },
    {
        "key": "dka_pseudostemi",
        "pmcids": ["PMC7182167", "PMC5267584"],
        "fig_nums": [1],
        "section": "Section 6: Electrolyte Derangements (paste after #tbl-electrolytes)",
        "fig_prefix": "fig-pmc-pseudostemi",
        "title_hint": "Metabolic pseudo-STEMI pattern in diabetic ketoacidosis and hyperkalemia mimicking acute anterior myocardial infarction",
    },
]


def http_get(url, timeout=30, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2.5 * (attempt + 1))
                continue
            raise
        except Exception:
            if attempt < retries - 1:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise


def clean_caption(text, max_len=210):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    # Bersihkan karakter agar aman di Markdown caption dan pdfLaTeX
    for ch, rep in [("[", "("), ("]", ")"), ("*", ""), ("_", " "), ("#", ""), ("$", "")]:
        text = text.replace(ch, rep)
    if len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0].rstrip(",;:-") + "."
    return text


def normalize_license(raw_text):
    t = (raw_text or "").lower()
    # Cari URL Creative Commons standar terlebih dahulu
    m = re.search(r"creativecommons\.org/licenses/([a-z\-]+)/([0-9\.]+)", t)
    if m:
        code = m.group(1).upper()
        ver = m.group(2)
        return f"CC {code} {ver}", True
    if "creativecommons.org/publicdomain/zero" in t or "cc0" in t:
        return "CC0 1.0", True
    if "public domain" in t:
        return "Public Domain", True
    # Deteksi teks lisensi tanpa URL
    m2 = re.search(r"cc[\s\-]+(by(?:\-nc)?(?:\-sa|\-nd)?)\s*([0-9\.]+)?", t)
    if m2:
        code = m2.group(1).upper()
        ver = m2.group(2) or "4.0"
        return f"CC {code} {ver}", True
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
    return "UNKNOWN / CHECK MANUALLY", False


def detect_raster_ext(raw_bytes):
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


def parse_fig_number(label, fallback_idx):
    m = re.search(r"(\d+)", label or "")
    return int(m.group(1)) if m else fallback_idx


def fetch_via_oa_package(pmcid):
    """Metode 1 (terbaik): Ambil arsip resmi PMC OA (.tar.gz) berisi NXML + gambar asli."""
    oa_url = f"https://www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi?id={pmcid}"
    xml_bytes = http_get(oa_url, timeout=25)
    root = ET.fromstring(xml_bytes)

    if root.find(".//error") is not None:
        return None

    tgz_href = None
    for link in root.findall(".//link"):
        if link.attrib.get("format") == "tgz":
            tgz_href = link.attrib.get("href", "")
            break
    if not tgz_href:
        return None

    if tgz_href.startswith("ftp://"):
        tgz_href = "https://" + tgz_href[len("ftp://"):]

    tgz_bytes = http_get(tgz_href, timeout=60)
    tf = tarfile.open(fileobj=io.BytesIO(tgz_bytes), mode="r:gz")

    members = {m.name: m for m in tf.getmembers() if m.isfile()}
    nxml_name = next((n for n in members if n.lower().endswith(".nxml")), None)
    if not nxml_name:
        return None

    nxml_str = tf.extractfile(members[nxml_name]).read().decode("utf-8", errors="ignore")
    doc = ET.fromstring(nxml_str)

    # Metadata sitasi (penulis pertama, tahun, jurnal, lisensi)
    surname_el = doc.find(".//contrib[@contrib-type='author']//surname")
    author = (surname_el.text.strip() + " et al.") if (surname_el is not None and surname_el.text) else "Authors"
    year_el = doc.find(".//pub-date/year")
    year = year_el.text.strip() if (year_el is not None and year_el.text) else "n.d."
    journal_el = doc.find(".//journal-title")
    journal = journal_el.text.strip() if (journal_el is not None and journal_el.text) else "PMC Open Access"

    lic_chunks = []
    for lic_el in doc.findall(".//license"):
        lic_chunks.append(" ".join(lic_el.itertext()))
        for k, v in lic_el.attrib.items():
            lic_chunks.append(v)
        for ext_el in lic_el.findall(".//ext-link"):
            lic_chunks.extend(ext_el.attrib.values())
    lic_name, lic_ok = normalize_license(" ".join(lic_chunks))

    # Peta nama file gambar raster (.jpg/.png) di dalam tar.gz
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
        return None

    return {
        "pmcid": pmcid,
        "author": author,
        "year": year,
        "journal": journal,
        "license": lic_name,
        "license_ok": lic_ok,
        "figures": figures,
        "method": "PMC OA tgz",
    }


def fetch_via_pmc_html(pmcid):
    """Metode 2 (fallback): Ambil metadata lisensi & URL cdn.ncbi.nlm.nih.gov dari halaman web PMC."""
    page_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
    page_html = http_get(page_url, timeout=30).decode("utf-8", errors="ignore")

    def meta_val(name):
        m = re.search(
            r'<meta\s+name="' + re.escape(name) + r'"\s+content="([^"]+)"',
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

    # Temukan semua blok <figure ...>...</figure>
    figures = []
    fig_blocks = re.findall(r"<figure\b[^>]*>.*?</figure>", page_html, flags=re.IGNORECASE | re.DOTALL)
    for idx, blk in enumerate(fig_blocks, 1):
        # Cari URL gambar penuh (hindari thumbnail .th.)
        img_urls = re.findall(r'https://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^\s"\'<>]+', blk)
        if not img_urls:
            continue
        chosen_url = next((u for u in img_urls if ".th." not in u.lower()), img_urls[0])
        chosen_url = html.unescape(chosen_url)

        m_lbl = re.search(r"(?:Figure|Fig\.?)\s*\d+", blk, flags=re.IGNORECASE)
        label = m_lbl.group(0) if m_lbl else f"Figure {idx}"

        m_cap = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", blk, flags=re.IGNORECASE | re.DOTALL)
        cap = clean_caption(m_cap.group(1)) if m_cap else ""

        figures.append({
            "num": parse_fig_number(label, idx),
            "label": label,
            "caption": cap,
            "url": chosen_url,
        })

    if not figures:
        return None

    return {
        "pmcid": pmcid,
        "author": author,
        "year": year,
        "journal": journal,
        "license": lic_name,
        "license_ok": lic_ok,
        "figures": figures,
        "method": "PMC HTML",
    }


def fetch_article(pmcid):
    try:
        res = fetch_via_oa_package(pmcid)
        if res:
            return res
    except Exception:
        pass
    try:
        res = fetch_via_pmc_html(pmcid)
        if res:
            return res
    except Exception:
        pass
    return None


def save_figure(out_stem, fig):
    if "bytes" in fig:
        raw = fig["bytes"]
        ext = fig["ext"]
    else:
        raw = http_get(fig["url"], timeout=30)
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


def write_snippets(records):
    by_sec = {}
    for rec in records:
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
            nd_note = "; reproduced unmodified for non-commercial education" if "ND" in it["license"] else ""
            cap_body = it["caption"] or it["title_hint"]
            src = f"{it['author']} ({it['year']}), {it['pmcid']} ({it['license']}{nd_note})."
            width_attr = "" if use_grid else ' width="85%"'
            lines.append(
                f"![{cap_body} Source: {src}]({it['file']}){{#{it['fig_id']}{width_attr}}}"
            )
            lines.append("")
        if use_grid:
            lines.append(":::")
            lines.append("")

    with open(SNIPPET_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description="Download Open-Access ECG figures from PMC")
    parser.add_argument(
        "--pmcid",
        help="Ekstrak semua gambar dari 1 artikel PMC tertentu (mis. PMC12188695)",
    )
    parser.add_argument(
        "--allow-unknown-license",
        action="store_true",
        help="Izinkan unduh walau lisensi CC tidak terdeteksi otomatis (cek manual sebelum upload!)",
    )
    args = parser.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)

    # Mode khusus: ekstrak 1 artikel PMC pilihan pengguna
    if args.pmcid:
        pmcid = args.pmcid.strip().upper()
        if not pmcid.startswith("PMC"):
            pmcid = "PMC" + pmcid
        print(f"Mengambil artikel {pmcid} ...")
        art = fetch_article(pmcid)
        if not art:
            sys.exit(f"GAGAL: Tidak dapat mengambil figur dari {pmcid}.")
        print(f"Metadata : {art['author']} ({art['year']}) | {art['journal']} | Method: {art['method']}")
        print(f"Lisensi  : {art['license']} (Verified CC/PD: {art['license_ok']})")
        if not art["license_ok"] and not args.allow_unknown_license:
            sys.exit("DIBATALKAN: Lisensi CC/Public Domain tidak terverifikasi. Cek halaman PMC dahulu.")

        custom_recs = []
        for fig in art["figures"]:
            stem = f"{pmcid.lower()}_fig{fig['num']}"
            rel_path, nbytes = save_figure(stem, fig)
            print(f"  OK -> {rel_path} ({nbytes:,} B) | {fig['label']}")
            custom_recs.append({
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
        old_path = SNIPPET_PATH
        globals()["SNIPPET_PATH"] = out_custom
        write_snippets(custom_recs)
        globals()["SNIPPET_PATH"] = old_path
        print(f"\nSnippet Quarto tersimpan di: {out_custom}")
        return

    # Mode batch: unduh 7 paket target kurasi
    saved_records = []
    failed_keys = []

    for idx, target in enumerate(TARGETS, 1):
        key = target["key"]
        print(f"[{idx}/{len(TARGETS)}] Target: {key} ({', '.join(target['pmcids'])}) ...")
        success_this = False

        for pmcid in target["pmcids"]:
            print(f"   -> Memeriksa {pmcid} ... ", end="", flush=True)
            art = fetch_article(pmcid)
            if not art:
                print("tidak tersedia/gagal ambil.")
                time.sleep(1.0)
                continue

            print(f"{art['method']} | Lisensi: {art['license']} | {len(art['figures'])} figur")
            if not art["license_ok"] and not args.allow_unknown_license:
                print("      SKIP: bukan lisensi Creative Commons / Public Domain yang terverifikasi.")
                time.sleep(1.0)
                continue

            # Pilih nomor figur yang diminta; jika tidak cocok persis, ambil figur pertama
            wanted = [f for f in art["figures"] if f["num"] in target["fig_nums"]]
            if not wanted:
                wanted = art["figures"][:1]

            count_saved = 0
            for fig in wanted:
                stem = f"pmc_{key}_fig{fig['num']}"
                try:
                    rel_path, nbytes = save_figure(stem, fig)
                    print(f"      OK -> {rel_path} ({nbytes:,} B) [{fig['label']}]")
                    saved_records.append({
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
                    count_saved += 1
                except Exception as e:
                    print(f"      WARN gagal simpan {fig['label']}: {e}")

            if count_saved > 0:
                success_this = True
                time.sleep(1.2)
                break
            time.sleep(1.0)

        if not success_this:
            failed_keys.append(key)

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(saved_records, f, indent=2)
    write_snippets(saved_records)

    print("\n============================================================")
    print(f"Selesai! Total gambar tersimpan: {len(saved_records)}")
    if failed_keys:
        print(f"Target gagal diambil: {', '.join(failed_keys)}")
    print(f"Snippet Quarto siap tempel: {SNIPPET_PATH}")
    print("Tip: Ekstrak gambar dari artikel PMC Open-Access lain kapan saja:")
    print("     python download_pmc_ecg.py --pmcid PMC12188695")
    print("============================================================")


if __name__ == "__main__":
    main()
