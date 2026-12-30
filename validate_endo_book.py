#!/usr/bin/env python3
"""
Validator & BibTeX Deduplicator untuk 'The Wiryadana's Notebook' (Quarto HTML + pdfLaTeX)
Khusus untuk part: Endocrinology & Metabolic Disorder (dan kompatibel lintas folder).

Fitur:
1. Audit & auto-deduplikasi kunci ganda di references.bib (dengan backup .bak).
2. Deteksi sitasi @key di file .qmd yang belum terdaftar di references.bib.
3. Audit diagram {mermaid}: cek posisi di dalam panel-tabset, arah flowchart LR,
   tanda kutip node, dan karakter ':' mentah.
4. Audit keamanan pdfLaTeX: en-dash/simbol Unicode di math mode, '%' tanpa escape,
   dan angka yang menempel langsung sesudah '$' penutup.
5. Audit tabel Markdown: tbl-colwidths == 100, maks 6 kolom, baris kosong pengapit
   caption, serta peringatan '*' mentah di dalam sel.
6. Audit fenced div Quarto (:::) yang belum tertutup, base-R tanpa package eksternal,
   serta sinkronisasi daftar bab aktif di _quarto.yml.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path


# ---------------------------------------------------------------------------
# 1. BibTeX Parser, Auditor, & Deduplicator
# ---------------------------------------------------------------------------

BIB_ENTRY_START = re.compile(r"^@([A-Za-z]+)\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)


def parse_bib_entries(text: str) -> list[dict]:
    """Memecah file .bib menjadi daftar entri lengkap berdasarkan keseimbangan kurung kurawal."""
    entries: list[dict] = []
    pos = 0
    n = len(text)

    while pos < n:
        match = BIB_ENTRY_START.search(text, pos)
        if not match:
            break

        entry_type = match.group(1).lower()
        key = match.group(2).strip()
        start_idx = match.start()
        line_no = text.count("\n", 0, start_idx) + 1

        # Lacak kurung kurawal dari '{' pembuka entri
        brace_idx = text.find("{", start_idx)
        depth = 0
        i = brace_idx
        while i < n:
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end_idx = i + 1
                    entries.append(
                        {
                            "type": entry_type,
                            "key": key,
                            "line": line_no,
                            "start": start_idx,
                            "end": end_idx,
                            "raw": text[start_idx:end_idx],
                        }
                    )
                    pos = end_idx
                    break
            i += 1
        else:
            # Kurung kurawal tidak tertutup sampai akhir file
            entries.append(
                {
                    "type": entry_type,
                    "key": key,
                    "line": line_no,
                    "start": start_idx,
                    "end": n,
                    "raw": text[start_idx:n],
                    "unclosed": True,
                }
            )
            break

    return entries


def audit_bibtex(bib_path: Path, fix_bib: bool = False) -> tuple[set[str], list[str]]:
    issues: list[str] = []
    if not bib_path.exists():
        return set(), [f"[ERROR] File BibTeX tidak ditemukan: {bib_path}"]

    text = bib_path.read_text(encoding="utf-8", errors="replace")
    entries = parse_bib_entries(text)

    seen: dict[str, list[dict]] = defaultdict(list)
    for e in entries:
        if e.get("unclosed"):
            issues.append(
                f"[BIB][ERROR] Baris {e['line']}: Entri '@{e['type']}{{{e['key']}' kurung kurawal tidak tertutup."
            )
        if e["type"] not in {"comment", "preamble", "string"}:
            seen[e["key"]].append(e)

    duplicates = {k: v for k, v in seen.items() if len(v) > 1}
    for key, occ in sorted(duplicates.items()):
        lines = ", ".join(str(x["line"]) for x in occ)
        issues.append(f"[BIB][DUP] Kunci ganda '{key}' pada baris: {lines}")

    if fix_bib and duplicates:
        backup_path = bib_path.with_suffix(bib_path.suffix + ".bak")
        shutil.copy2(bib_path, backup_path)

        # Hapus semua kemunculan ke-2 dst. dari belakang agar indeks tetap valid
        spans_to_remove = []
        for occ in duplicates.values():
            for dup_entry in occ[1:]:
                spans_to_remove.append((dup_entry["start"], dup_entry["end"]))
        spans_to_remove.sort(key=lambda s: s[0], reverse=True)

        cleaned = text
        for s_idx, e_idx in spans_to_remove:
            # Sertakan newline kosong ekstra sesudahnya agar rapi
            while e_idx < len(cleaned) and cleaned[e_idx] in "\r\n":
                e_idx += 1
            cleaned = cleaned[:s_idx] + cleaned[e_idx:]

        bib_path.write_text(cleaned, encoding="utf-8", newline="\n")
        print(
            f"[OK] Deduplikasi selesai: {len(spans_to_remove)} entri ganda dihapus. "
            f"Cadangan disimpan di: {backup_path.name}"
        )

    return set(seen.keys()), issues


# ---------------------------------------------------------------------------
# 2. Quarto .qmd Validator
# ---------------------------------------------------------------------------

UNICODE_MATH_HAZARDS = {
    "\u2013": "en-dash (–)",
    "\u2014": "em-dash (—)",
    "\u2212": "unicode minus (−)",
    "\u2264": "unicode <=",
    "\u2265": "unicode >=",
    "\u00b1": "unicode +-",
    "\u00d7": "unicode times",
    "\u03b1": "unicode alpha",
    "\u03b2": "unicode beta",
    "\u03bc": "unicode mu",
    "\u00b5": "unicode micro",
}

CITE_KEY_RE = re.compile(r"(?<![A-Za-z0-9_\\])@([A-Za-z][A-Za-z0-9_:-]*)")
CROSSREF_PREFIXES = ("sec-", "tbl-", "fig-", "eq-", "lst-", "thm-", "lem-", "cor-", "prp-", "cnj-", "def-", "exm-", "exr-")

INLINE_MATH_RE = re.compile(r"(?<!\\)(?<!\$)\$(?!\$)(.+?)(?<!\\)(?<!\$)\$(?!\$)")
DIGIT_AFTER_MATH_RE = re.compile(r"(?<!\\)(?<!\$)\$(?!\$)([^\n$]+?)(?<!\\)(?<!\$)\$([0-9])")
COLWIDTHS_RE = re.compile(r'tbl-colwidths\s*=\s*"\[([0-9,\s]+)\]"')
MERMAID_NODE_RE = re.compile(r"([A-Za-z0-9_]+)\s*([\[\(\{]+)(.+?)([\]\)\}]+)")


def is_likely_currency(inner: str) -> bool:
    """Mengurangi false-positive pada teks mata uang seperti '$50 to $100'."""
    stripped = inner.strip()
    if not stripped:
        return True
    if stripped[0].isdigit() and "\\" not in stripped and "^" not in stripped and "_" not in stripped:
        if any(word in stripped.lower() for word in (" to ", " and ", " or ", " per ", " usd", " million")):
            return True
    return False


def validate_qmd(qmd_path: Path, bib_keys: set[str]) -> list[str]:
    issues: list[str] = []
    rel = qmd_path.as_posix()
    lines = qmd_path.read_text(encoding="utf-8", errors="replace").splitlines()

    in_code = False
    code_fence_len = 0
    code_lang = ""
    code_start_line = 0

    div_stack: list[tuple[int, str]] = []
    in_panel_tabset = False

    mermaid_has_direction = False
    mermaid_lines: list[tuple[int, str]] = []

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()

        # --- Deteksi pagar code block (``` atau ````) ---
        fence_match = re.match(r"^(`{3,})(.*)$", stripped)
        if fence_match:
            ticks = len(fence_match.group(1))
            rest = fence_match.group(2).strip()
            if not in_code:
                in_code = True
                code_fence_len = ticks
                code_lang = rest.lower()
                code_start_line = idx
                if "mermaid" in code_lang:
                    mermaid_has_direction = False
                    mermaid_lines = []
                    if in_panel_tabset:
                        issues.append(
                            f"{rel}:{idx}: [MERMAID][ERROR] Blok {{mermaid}} berada DI DALAM panel-tabset!"
                        )
            elif ticks >= code_fence_len and rest == "":
                # Evaluasi blok mermaid saat ditutup
                if "mermaid" in code_lang:
                    if not mermaid_has_direction:
                        issues.append(
                            f"{rel}:{code_start_line}: [MERMAID][WARN] Tidak memakai 'flowchart LR'."
                        )
                    for m_ln, m_txt in mermaid_lines:
                        if m_txt.startswith("%%") or m_txt.startswith("style ") or m_txt.startswith("classDef "):
                            continue
                        if m_txt.count("(") != m_txt.count(")") or m_txt.count("[") != m_txt.count("]"):
                            issues.append(
                                f"{rel}:{m_ln}: [MERMAID][WARN] Kurung tidak seimbang: {m_txt[:70]}"
                            )
                        # Cek teks node dengan ':' mentah di luar tanda kutip
                        if "-->" not in m_txt and "---" not in m_txt:
                            for nm in MERMAID_NODE_RE.finditer(m_txt):
                                label = nm.group(3).strip()
                                if not (label.startswith('"') and label.endswith('"')):
                                    issues.append(
                                        f"{rel}:{m_ln}: [MERMAID][WARN] Label node belum dibungkus tanda kutip ganda: {label[:50]}"
                                    )
                                if ":" in label and not label.startswith('"'):
                                    issues.append(
                                        f"{rel}:{m_ln}: [MERMAID][ERROR] Titik dua ':' mentah pada node: {label[:50]}"
                                    )
                in_code = False
                code_lang = ""
            continue

        # --- Pemeriksaan DI DALAM blok kode ---
        if in_code:
            if "mermaid" in code_lang:
                if stripped.startswith("flowchart LR"):
                    mermaid_has_direction = True
                elif stripped.startswith(("flowchart TD", "flowchart TB", "graph TD", "graph TB")):
                    issues.append(
                        f"{rel}:{idx}: [MERMAID][WARN] Gunakan 'flowchart LR', ditemukan: '{stripped}'."
                    )
                mermaid_lines.append((idx, stripped))
            elif "{r" in code_lang:
                if re.search(r"\b(library|require)\s*\(", line):
                    issues.append(
                        f"{rel}:{idx}: [BASE-R][WARN] Memanggil package eksternal ({stripped[:60]}). Wajib base-R murni."
                    )
                if "expression(" in line:
                    issues.append(
                        f"{rel}:{idx}: [BASE-R][WARN] Hindari 'expression()' kompleks di plot base-R."
                    )
            continue

        # --- Deteksi Quarto Fenced Divs (:::) ---
        div_match = re.match(r"^(:{3,})\s*(.*)$", stripped)
        if div_match:
            attrs = div_match.group(2).strip()
            if attrs:
                div_stack.append((idx, attrs))
                if "panel-tabset" in attrs:
                    in_panel_tabset = True
            else:
                if not div_stack:
                    issues.append(
                        f"{rel}:{idx}: [DIV][ERROR] Penutup ':::' tanpa pembuka yang sesuai."
                    )
                else:
                    div_stack.pop()
                    in_panel_tabset = any("panel-tabset" in d[1] for d in div_stack)
            continue

        # --- Pemeriksaan Keamanan pdfLaTeX (Math Mode) ---
        for m in INLINE_MATH_RE.finditer(line):
            inner = m.group(1)
            if is_likely_currency(inner):
                continue
            for ch, desc in UNICODE_MATH_HAZARDS.items():
                if ch in inner:
                    issues.append(
                        f"{rel}:{idx}: [LATEX][ERROR] Karakter {desc} di dalam math mode: ${inner}$"
                    )
            if re.search(r"(?<!\\)%", inner):
                issues.append(
                    f"{rel}:{idx}: [LATEX][ERROR] Tanda '%' tanpa backslash di dalam math mode: ${inner}$"
                )

        for m in DIGIT_AFTER_MATH_RE.finditer(line):
            if not is_likely_currency(m.group(1)):
                issues.append(
                    f"{rel}:{idx}: [LATEX][WARN] Angka menempel tepat sesudah '$' penutup: ${m.group(1)}${m.group(2)}"
                )

        # --- Pemeriksaan Caption & Struktur Tabel Markdown ---
        if stripped.startswith(": ") and "#tbl-" in stripped:
            prev_blank = idx == 1 or lines[idx - 2].strip() == ""
            next_blank = idx == len(lines) or lines[idx].strip() == ""
            if not prev_blank or not next_blank:
                issues.append(
                    f"{rel}:{idx}: [TABLE][WARN] Baris caption tabel wajib diapit 1 baris kosong sebelum & sesudahnya."
                )
            if ".striped" not in stripped or ".hover" not in stripped:
                issues.append(
                    f"{rel}:{idx}: [TABLE][WARN] Caption tabel belum mencantumkan kelas '.striped .hover'."
                )
            cw = COLWIDTHS_RE.search(stripped)
            if not cw:
                issues.append(
                    f"{rel}:{idx}: [TABLE][WARN] Caption tabel belum mencantumkan tbl-colwidths."
                )
            else:
                widths = [int(x.strip()) for x in cw.group(1).split(",") if x.strip()]
                if sum(widths) != 100:
                    issues.append(
                        f"{rel}:{idx}: [TABLE][ERROR] Jumlah tbl-colwidths = {sum(widths)} (harus 100)."
                    )
                if len(widths) > 6:
                    issues.append(
                        f"{rel}:{idx}: [TABLE][WARN] Jumlah kolom ({len(widths)}) melebihi batas maksimal 6 kolom."
                    )

        # Peringatan tanda '*' mentah (catatan kaki) di sel tabel
        if stripped.startswith("|") and stripped.endswith("|"):
            # Hilangkan bold (**...**) dan italic (*kata*) sebelum mengecek '*' tunggal di ujung kata
            no_bold = re.sub(r"\*\*[^*]+\*\*", "", stripped)
            if re.search(r"[A-Za-z0-9]\*(?=\s|\|)", no_bold):
                issues.append(
                    f"{rel}:{idx}: [TABLE][WARN] Ditemukan tanda '*' mentah di sel tabel; ganti dengan superskrip ^a^, ^b^."
                )

        # --- Pemeriksaan Terminologi & Klaim Editorial ---
        if re.search(r"\bpictmonics?\b", line, re.IGNORECASE):
            issues.append(
                f"{rel}:{idx}: [STYLE][WARN] Gunakan label 'Visual Mnemonic', bukan istilah bermerek."
            )
        if re.search(r"\baudited\b", line, re.IGNORECASE) and ("fig-cap" in line or stripped.startswith(": ")):
            issues.append(
                f"{rel}:{idx}: [STYLE][WARN] Hindari klaim 'audited' yang tidak terverifikasi pada caption."
            )

        # --- Pemeriksaan Kunci Sitasi BibTeX ---
        if bib_keys:
            for cm in CITE_KEY_RE.finditer(line):
                ckey = cm.group(1)
                if ckey.startswith(CROSSREF_PREFIXES):
                    continue
                # Abaikan email (mis. nama@domain.com)
                if cm.start() > 0 and line[cm.start() - 1] not in " [;(-":
                    continue
                if ckey not in bib_keys:
                    issues.append(
                        f"{rel}:{idx}: [CITE][ERROR] Kunci sitasi '@{ckey}' tidak ditemukan di references.bib."
                    )

    # Sisa div yang belum tertutup di akhir file
    for d_ln, d_attrs in div_stack:
        issues.append(
            f"{rel}:{d_ln}: [DIV][ERROR] Fenced div '::: {d_attrs}' tidak pernah ditutup sampai akhir berkas."
        )

    return issues


# ---------------------------------------------------------------------------
# 3. Sinkronisasi _quarto.yml
# ---------------------------------------------------------------------------

def audit_quarto_yml(yml_path: Path, root: Path) -> list[str]:
    issues: list[str] = []
    if not yml_path.exists():
        return [f"[YML][WARN] Tidak menemukan {yml_path}"]

    lines = yml_path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_endo_part = False
    for idx, line in enumerate(lines, start=1):
        if "Endocrinology & Metabolic Disorder" in line:
            in_endo_part = True
            continue
        if in_endo_part and re.match(r"^\s*-\s*part:", line):
            break
        if in_endo_part:
            m = re.match(r"^\s*-\s*([^\s#]+\.qmd)\s*$", line)
            if m:
                chapter_rel = m.group(1)
                if not (root / chapter_rel).exists():
                    issues.append(
                        f"_quarto.yml:{idx}: [YML][ERROR] Bab aktif '{chapter_rel}' belum ada di disk!"
                    )
    return issues


# ---------------------------------------------------------------------------
# Main CLI
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validator Quarto & Deduplikator BibTeX untuk The Wiryadana's Notebook"
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Direktori akar proyek Quarto (default: direktori saat ini)",
    )
    parser.add_argument(
        "--target",
        type=str,
        default="endocrinology",
        help="Subfolder bab target yang akan diaudit (default: endocrinology)",
    )
    parser.add_argument(
        "--fix-bib",
        action="store_true",
        help="Hapus otomatis kunci ganda di references.bib (cadangan .bak dibuat otomatis)",
    )
    args = parser.parse_args()

    root: Path = args.root.resolve()
    bib_path = root / "references.bib"
    yml_path = root / "_quarto.yml"

    print(f"=== Audit Proyek Quarto: {root} ===\n")

    bib_keys, bib_issues = audit_bibtex(bib_path, fix_bib=args.fix_bib)
    yml_issues = audit_quarto_yml(yml_path, root)

    qmd_files: list[Path] = []
    bridge_file = root / "endocrine_metabolism.qmd"
    if bridge_file.exists():
        qmd_files.append(bridge_file)

    target_dir = root / args.target
    if target_dir.exists() and target_dir.is_dir():
        qmd_files.extend(sorted(target_dir.glob("*.qmd")))

    qmd_issues: list[str] = []
    for qf in qmd_files:
        qmd_issues.extend(validate_qmd(qf, bib_keys))

    all_issues = bib_issues + yml_issues + qmd_issues

    print(f"File .qmd diperiksa : {len(qmd_files)}")
    print(f"Kunci BibTeX unik   : {len(bib_keys)}")
    print(f"Total temuan        : {len(all_issues)}\n")

    if all_issues:
        for item in all_issues:
            print(" -", item)
        return 1

    print("[CLEAN] Tidak ada galat BibTeX, Mermaid, pdfLaTeX, div, atau tabel terdeteksi!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
