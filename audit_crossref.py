import re
from pathlib import Path
from difflib import get_close_matches

SKIP_DIRS = {"docs", "_book", "_freeze", ".quarto", ".git"}

missing_secs = [
    "sec-af-svt",
    "sec-pericardial-myocardial-disease",
    "sec-kidney-replacement-therapy",
    "sec-thyroid-function-emergencies",
    "sec-cirrhosis-portal-hypertension",
    "sec-tuberculous-pleurisy",
    "sec-pulmonary-nodules-benign-malignant",
    "sec-other-pulmonary-tumors",
    "sec-mediastinal-disorders-tumors",
    "sec-perioperative-pulmonary-medicine",
    "sec-non-infectious-pneumonia-mimics",
    "sec-pulmonary-comorbidity-drug-adjustments",
    "sec-nephro-diuretics-pharmacology",
]

defined_secs = {}
for p in Path(".").rglob("*.qmd"):
    if any(part in SKIP_DIRS for part in p.parts):
        continue
    text = p.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r"\{#(sec-[a-zA-Z0-9_-]+)", text):
        defined_secs[m.group(1)] = str(p)

all_ids = sorted(defined_secs.keys())
print("=== HASIL PENCOCOKAN @sec-... ===\n")
for target in missing_secs:
    if target in defined_secs:
        print(f"[ADA DI FILE, CEK _quarto.yml] {target} -> {defined_secs[target]}")
        continue
    # Cari kemiripan nama dan kecocokan kata kunci
    tokens = [t for t in target.replace("sec-", "").split("-") if len(t) > 2]
    keyword_hits = [sid for sid in all_ids if any(t in sid for t in tokens)]
    fuzzy_hits = get_close_matches(target, all_ids, n=3, cutoff=0.45)
    candidates = list(dict.fromkeys(fuzzy_hits + keyword_hits))[:4]
    if candidates:
        print(f"[MISMATCH / KANDIDAT] @{target}")
        for c in candidates:
            print(f"    -> #{c}  ({defined_secs[c]})")
    else:
        print(f"[BELUM ADA BAB] @{target}")
