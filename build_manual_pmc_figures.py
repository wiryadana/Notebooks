#!/usr/bin/env python3
"""
Pure Python 3 builder (Windows cmd.exe compatible, stdlib only)
Scans images/thoracic_usg/manual/PMC*/ directories, verifies binary JPEG/PNG
headers for pdfLaTeX safety, fetches exact article metadata, license, and
figure captions from Europe PMC REST API, and generates:
  1. images/thoracic_usg/manual/manual_snippets.qmd
  2. images/thoracic_usg/manual/manual_references.bib  (deduplicated vs references.bib)
  3. images/thoracic_usg/manual/manual_attribution_rows.md

Usage in Windows cmd.exe:
    python3 build_manual_pmc_figures.py
"""

import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

MANUAL_DIR = Path("images") / "thoracic_usg" / "manual"
EXISTING_BIB = Path("references.bib")
EPMC_SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
EPMC_XML = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
USER_AGENT = "WiryadanaNotebookBot/1.4 (educational Quarto book; local metadata builder)"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff"}


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    return " ".join(html.unescape(text).split())


def http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def detect_binary_format(path: Path) -> str:
    data = path.read_bytes()[:16]
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP (UNSAFE FOR PDFLATEX - CONVERT TO JPG/PNG!)"
    if data.startswith(b"GIF8"):
        return "GIF (UNSAFE FOR PDFLATEX - CONVERT TO PNG!)"
    if data.startswith(b"II*\x00") or data.startswith(b"MM\x00*"):
        return "TIFF (UNSAFE FOR PDFLATEX - CONVERT TO PNG!)"
    return "UNKNOWN/NON-RASTER"


def fetch_epmc_metadata(pmcid: str) -> dict:
    params = {
        "query": f"PMCID:{pmcid}",
        "format": "json",
        "resultType": "core",
        "pageSize": "1",
    }
    url = f"{EPMC_SEARCH}?{urllib.parse.urlencode(params)}"
    meta = {
        "pmcid": pmcid,
        "pmid": "",
        "doi": "",
        "title": f"Article {pmcid}",
        "authors_bib": "Unknown Author",
        "authors_short": "Unknown Author",
        "first_last": pmcid.lower(),
        "journal": "",
        "year": "",
        "volume": "",
        "issue": "",
        "pages": "",
        "license": "",
        "license_url": "",
        "fig_captions": {},
        "table_captions": {},
    }

    try:
        payload = json.loads(http_get(url).decode("utf-8", errors="replace"))
        results = payload.get("resultList", {}).get("result", [])
        if results:
            r = results[0]
            meta["pmid"] = str(r.get("pmid", ""))
            meta["doi"] = str(r.get("doi", ""))
            meta["title"] = clean_text(r.get("title", "")) or meta["title"]
            jinfo = r.get("journalInfo", {})
            meta["journal"] = clean_text(jinfo.get("journal", {}).get("title", ""))
            meta["year"] = str(jinfo.get("yearOfPublication", "") or r.get("pubYear", ""))
            meta["volume"] = str(jinfo.get("volume", ""))
            meta["issue"] = str(jinfo.get("issue", ""))
            meta["pages"] = str(r.get("pageInfo", ""))
            meta["license"] = str(r.get("license", "") or "")

            authors = r.get("authorList", {}).get("author", [])
            bib_names = []
            short_names = []
            for idx, a in enumerate(authors):
                ln = clean_text(a.get("lastName", ""))
                fn = clean_text(a.get("firstName", "") or a.get("initials", ""))
                full = clean_text(a.get("fullName", ""))
                if ln:
                    if idx == 0:
                        meta["first_last"] = re.sub(r"[^a-z0-9]", "", ln.lower()) or pmcid.lower()
                    bib_names.append(f"{ln}, {fn}" if fn else ln)
                    short_names.append(f"{ln} {a.get('initials', '')}".strip())
                elif full:
                    bib_names.append(full)
                    short_names.append(full)
            if bib_names:
                meta["authors_bib"] = " and ".join(bib_names)
                meta["authors_short"] = (
                    f"{short_names[0]} et al." if len(short_names) > 2 else ", ".join(short_names)
                )
    except Exception as exc:
        print(f"  [WARN] Europe PMC metadata fetch failed for {pmcid}: {exc}")

    # Fetch fullTextXML for exact figure/table captions and license URL
    try:
        xml_bytes = http_get(EPMC_XML.format(pmcid=pmcid), timeout=35)
        root = ET.fromstring(xml_bytes)

        # License check from XML
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag == "license":
                for k, v in elem.attrib.items():
                    if k.endswith("href") and "creativecommons" in v.lower():
                        meta["license_url"] = v.strip()
                txt = clean_text("".join(elem.itertext()))
                if not meta["license"] and txt:
                    if "by-nc-sa" in txt.lower():
                        meta["license"] = "CC BY-NC-SA"
                    elif "by-nc-nd" in txt.lower():
                        meta["license"] = "CC BY-NC-ND"
                    elif "by-nc" in txt.lower():
                        meta["license"] = "CC BY-NC"
                    elif "by-sa" in txt.lower():
                        meta["license"] = "CC BY-SA"
                    elif "cc0" in txt.lower() or "public domain" in txt.lower():
                        meta["license"] = "CC0"
                    elif "attribution" in txt.lower() or "cc by" in txt.lower():
                        meta["license"] = "CC BY"
            elif tag == "license_ref":
                ref = clean_text("".join(elem.itertext()))
                if "creativecommons" in ref.lower():
                    meta["license_url"] = ref

        # Extract <fig> captions keyed by figure number (1, 2, 3...)
        for fig in root.iter():
            tag = fig.tag.split("}")[-1]
            if tag == "fig":
                lbl = ""
                cap = ""
                for child in fig.iter():
                    ctag = child.tag.split("}")[-1]
                    if ctag == "label" and not lbl:
                        lbl = clean_text("".join(child.itertext()))
                    elif ctag == "caption" and not cap:
                        cap = clean_text("".join(child.itertext()))
                m = re.search(r"(\d+)", lbl)
                if m and cap:
                    meta["fig_captions"][int(m.group(1))] = (lbl, cap)
            elif tag == "table-wrap":
                lbl = ""
                cap = ""
                for child in fig.iter():
                    ctag = child.tag.split("}")[-1]
                    if ctag == "label" and not lbl:
                        lbl = clean_text("".join(child.itertext()))
                    elif ctag == "caption" and not cap:
                        cap = clean_text("".join(child.itertext()))
                m = re.search(r"(\d+)", lbl)
                if m and cap:
                    meta["table_captions"][int(m.group(1))] = (lbl, cap)
    except Exception as exc:
        print(f"  [INFO] Full-text XML unavailable/skipped for {pmcid}: {exc}")

    # Normalize license string & URL
    lic_low = meta["license"].lower()
    if not meta["license_url"] and lic_low:
        if "by-nc-sa" in lic_low:
            meta["license_url"] = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
        elif "by-nc-nd" in lic_low:
            meta["license_url"] = "https://creativecommons.org/licenses/by-nc-nd/4.0/"
        elif "by-nc" in lic_low:
            meta["license_url"] = "https://creativecommons.org/licenses/by-nc/4.0/"
        elif "by-sa" in lic_low:
            meta["license_url"] = "https://creativecommons.org/licenses/by-sa/4.0/"
        elif "cc0" in lic_low:
            meta["license_url"] = "https://creativecommons.org/publicdomain/zero/1.0/"
        elif "by" in lic_low:
            meta["license_url"] = "https://creativecommons.org/licenses/by/4.0/"
    if not meta["license"]:
        meta["license"] = "Open Access (verify exact CC version on PMC)"

    return meta


def shorten_caption(text: str, max_len: int = 230) -> str:
    text = text.replace("[", "(").replace("]", ")")
    if len(text) <= max_len:
        return text
    cut = text[:max_len].rsplit(" ", 1)[0].rstrip(".,;:")
    return cut + "."


def guess_file_caption(fname: str, meta: dict) -> str:
    low = fname.lower()
    m_fig = re.search(r"fig(?:ure)?[_\-\s]*(\d+)", low)
    if m_fig:
        num = int(m_fig.group(1))
        if num in meta["fig_captions"]:
            lbl, cap = meta["fig_captions"][num]
            return f"{lbl}: {shorten_caption(cap)}"
        return f"Figure {num} from {meta['authors_short']} ({meta['year']})."

    m_tbl = re.search(r"table[_\-\s]*(\d+)", low)
    if m_tbl:
        num = int(m_tbl.group(1))
        if num in meta["table_captions"]:
            lbl, cap = meta["table_captions"][num]
            return f"{lbl}: {shorten_caption(cap)}"
        return f"Table {num} from {meta['authors_short']} ({meta['year']})."

    # Descriptive filenames (e.g., PMC8991486, PMC8995520, PMC7103016 supplementary)
    pretty = Path(fname).stem.replace("_", " ").replace("-", " ").strip().capitalize()
    return f"{pretty} ({meta['authors_short']}, {meta['year']})."


def load_existing_bib_identifiers() -> Tuple[set, set, set]:
    keys, dois, pmcids = set(), set(), set()
    if not EXISTING_BIB.exists():
        return keys, dois, pmcids
    txt = EXISTING_BIB.read_text(encoding="utf-8", errors="replace")
    keys.update(k.lower() for k in re.findall(r"@\w+\s*\{\s*([^,\s]+)", txt))
    dois.update(d.lower().strip() for d in re.findall(r"doi\s*=\s*[\{\"]([^\}\"]+)", txt, flags=re.I))
    pmcids.update(p.upper() for p in re.findall(r"PMC\d+", txt))
    return keys, dois, pmcids


def make_bib_key(meta: dict, used_keys: set) -> str:
    base = f"{meta['first_last']}_{meta['year'] or 'nd'}"
    key = base
    if key.lower() in used_keys:
        key = f"{base}_{meta['pmcid'].lower()}"
    used_keys.add(key.lower())
    return key


def format_bibtex(key: str, meta: dict) -> str:
    lines = [
        f"@article{{{key},",
        f"  author  = {{{meta['authors_bib']}}},",
        f"  title   = {{{meta['title']}}},",
    ]
    if meta["journal"]:
        lines.append(f"  journal = {{{meta['journal']}}},")
    if meta["volume"]:
        lines.append(f"  volume  = {{{meta['volume']}}},")
    if meta["issue"]:
        lines.append(f"  number  = {{{meta['issue']}}},")
    if meta["pages"]:
        lines.append(f"  pages   = {{{meta['pages'].replace('-', '--')}}},")
    if meta["year"]:
        lines.append(f"  year    = {{{meta['year']}}},")
    if meta["doi"]:
        lines.append(f"  doi     = {{{meta['doi']}}},")
    note_parts = [f"PMCID: {meta['pmcid']}"]
    if meta["pmid"]:
        note_parts.append(f"PMID: {meta['pmid']}")
    lines.append(f"  note    = {{{'; '.join(note_parts)}}}")
    lines.append("}")
    return "\n".join(lines)


def main() -> int:
    if not MANUAL_DIR.exists():
        print(f"[ERROR] Directory not found: {MANUAL_DIR.resolve()}")
        return 1

    pmc_dirs = sorted(
        [d for d in MANUAL_DIR.iterdir() if d.is_dir() and re.match(r"^PMC\d+$", d.name, re.I)],
        key=lambda p: p.name.upper(),
    )
    if not pmc_dirs:
        print(f"[ERROR] No PMC* folders found in {MANUAL_DIR.resolve()}")
        return 1

    existing_keys, existing_dois, existing_pmcids = load_existing_bib_identifiers()
    used_keys = set(existing_keys)

    qmd_blocks: List[str] = [
        "<!-- Auto-generated Quarto figure panels for all manual PMC images -->",
        "<!-- Copy each panel into its corresponding section in thoracic_usg.qmd -->",
        "",
    ]
    bib_entries: List[str] = [
        "% ==============================================================================",
        "% New BibTeX Entries for Manual PMC Figures in thoracic_usg.qmd",
        "% (Deduplicated against existing references.bib)",
        "% ==============================================================================",
        "",
    ]
    attr_rows: List[str] = []

    total_files = 0
    unsafe_files: List[str] = []

    print(f"Scanning {len(pmc_dirs)} PMC folders in {MANUAL_DIR.resolve()}...\n")

    for pdir in pmc_dirs:
        pmcid = pdir.name.upper()
        files = sorted(
            [f for f in pdir.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS],
            key=lambda p: p.name.lower(),
        )
        if not files:
            continue

        print(f"[{pmcid}] ({len(files)} files) -> fetching Europe PMC metadata...")
        meta = fetch_epmc_metadata(pmcid)
        print(f"  Title   : {meta['title'][:100]}")
        print(f"  Authors : {meta['authors_short']} ({meta['year']}) | {meta['journal']}")
        print(f"  License : {meta['license']} {meta['license_url']}")

        # Check binary safety of every file
        for f in files:
            total_files += 1
            fmt = detect_binary_format(f)
            if "UNSAFE" in fmt or "UNKNOWN" in fmt:
                unsafe_files.append(f"{pmcid}/{f.name} -> {fmt}")
                print(f"  [ALERT] {f.name}: {fmt}")
            else:
                print(f"  [OK]    {f.name} ({f.stat().st_size // 1024} KB, {fmt})")

        # Determine citation key & deduplicate BibTeX
        doi_low = meta["doi"].lower().strip()
        already_in_bib = (pmcid in existing_pmcids) or (doi_low and doi_low in existing_dois)
        if already_in_bib:
            # Try to find existing key in references.bib
            bib_key = f"{meta['first_last']}_{meta['year'] or 'nd'}"
            if EXISTING_BIB.exists():
                raw_bib = EXISTING_BIB.read_text(encoding="utf-8", errors="replace")
                for block in raw_bib.split("@"):
                    if (doi_low and doi_low in block.lower()) or (pmcid in block):
                        m_k = re.search(r"^\w+\s*\{\s*([^,\s]+)", block)
                        if m_k:
                            bib_key = m_k.group(1)
                            break
            print(f"  [BIB]   Already in references.bib as @{bib_key} (skipped duplicate)\n")
        else:
            bib_key = make_bib_key(meta, used_keys)
            bib_entries.append(format_bibtex(bib_key, meta))
            bib_entries.append("")
            print(f"  [BIB]   Added new BibTeX entry: @{bib_key}\n")

        # Build Quarto multi-panel block(s)
        ncol = 3 if len(files) in (3, 5, 6, 9) else 2
        qmd_blocks.append(f"### {pmcid} — {meta['authors_short']} ({meta['year']})")
        qmd_blocks.append("")
        qmd_blocks.append(f"::: {{#fig-manual-{pmcid.lower()} layout-ncol={ncol}}}")
        qmd_blocks.append("")
        for idx, f in enumerate(files, start=1):
            rel_path = f"images/thoracic_usg/manual/{pdir.name}/{f.name}"
            cap = guess_file_caption(f.name, meta)
            sub_id = f"#fig-{pmcid.lower()}-{idx}"
            qmd_blocks.append(f"![{cap}]({rel_path}){{{sub_id}}}")
            qmd_blocks.append("")

            lic_md = (
                f"[{meta['license']}]({meta['license_url']})"
                if meta["license_url"].startswith("http")
                else meta["license"]
            )
            safe_title = meta["title"].replace("|", "-")
            safe_auth = f"{meta['authors_short']} — *{meta['journal']}* ({meta['year']})".replace("|", "-")
            attr_rows.append(
                f"| `manual/{pdir.name}/{f.name}` | {shorten_caption(cap, 90).replace('|', '-')} "
                f"| Manual PMC OA | {safe_title} ({pmcid}) | {safe_auth} | {lic_md} "
                f"| https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/ |"
            )

        qmd_blocks.append(
            f"{meta['title']}. Adapted from {meta['authors_short']} [@{bib_key}] ({meta['license']})."
        )
        qmd_blocks.append(":::")
        qmd_blocks.append("")

    # Write outputs
    out_qmd = MANUAL_DIR / "manual_snippets.qmd"
    out_bib = MANUAL_DIR / "manual_references.bib"
    out_attr = MANUAL_DIR / "manual_attribution_rows.md"

    out_qmd.write_text("\n".join(qmd_blocks) + "\n", encoding="utf-8")
    out_bib.write_text("\n".join(bib_entries) + "\n", encoding="utf-8")
    out_attr.write_text("\n".join(attr_rows) + "\n", encoding="utf-8")

    print("=" * 72)
    print(f"Processed {total_files} files across {len(pmc_dirs)} PMC folders.")
    print(f"1. Quarto figure panels : {out_qmd.resolve()}")
    print(f"2. New BibTeX entries   : {out_bib.resolve()}")
    print(f"3. Attribution rows     : {out_attr.resolve()}")
    if unsafe_files:
        print("\n[WARNING] Convert these non-JPEG/PNG files before pdfLaTeX build:")
        for u in unsafe_files:
            print(f"  - {u}")
    else:
        print("\nAll files passed JPEG/PNG binary verification (HTML & pdfLaTeX safe).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
