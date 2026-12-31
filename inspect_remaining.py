import re
from pathlib import Path

SKIP = {"docs", "_book", "_freeze", ".quarto", ".git"}

print("=== 1. CEK 3 BLOK @fig-... ===")
fig_checks = [
    ("nephrology/diuretics_renal_pharmacology.qmd", 185, 240),
    ("guideline_updates/tb_hiv_updates.qmd", 18, 38),
    ("guideline_updates/cardiology_updates.qmd", 19, 38),
]
for fpath, s, e in fig_checks:
    p = Path(fpath)
    print(f"\n--- {fpath} (baris {s}-{e}) ---")
    if not p.exists():
        print("FILE TIDAK DITEMUKAN")
        continue
    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    for i in range(max(1, s), min(len(lines), e) + 1):
        print(f"{i:4d}: {lines[i-1]}")

print("\n=== 2. HEADING BARIS 1 (# ...) SEMUA BAB KANDIDAT ===")
keywords = [
    "atrial", "pericard", "myocard", "kidney", "dialys", "krt", "thyroid",
    "cirrhos", "portal", "tubercul", "pleur", "nodul", "tumor", "mediastin",
    "diuretic", "lung_cancer", "nephro", "endocrin"
]
for p in sorted(Path(".").rglob("*.qmd")):
    if any(part in SKIP for part in p.parts):
        continue
    low = str(p).lower()
    if any(k in low for k in keywords):
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        h1 = next((l for l in lines if re.match(r"^#\s+", l)), "(TIDAK ADA HEADING #)")
        print(f"{str(p):58s} | {h1}")
