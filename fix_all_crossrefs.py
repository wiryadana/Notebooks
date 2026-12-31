import re
from pathlib import Path

# 1. Perbaiki 13 mismatch @sec-...
sec_fixes = {
    "cardiology/perioperative_cardioobstetrics_achd.qmd": [
        ("sec-af-svt", "sec-atrial-fibrillation-svt"),
    ],
    "cardiology/systemic_diseases_heart.qmd": [
        ("sec-pericardial-myocardial-disease", "sec-pericardial-myocardial"),
        ("sec-kidney-replacement-therapy", "sec-krt"),
        ("sec-thyroid-function-emergencies", "sec-thyroid-emergencies"),
    ],
    "respirology/pleural_diseases.qmd": [
        ("sec-cirrhosis-portal-hypertension", "sec-cirrhosis-portal-htn"),
        ("sec-tuberculous-pleurisy", "sec-tb-pleurisy"),
    ],
    "respirology/lung_cancer_nsclc.qmd": [
        ("sec-pulmonary-nodules-benign-malignant", "sec-pulmonary-nodules"),
        ("sec-other-pulmonary-tumors", "sec-other-lung-tumors"),
        ("sec-mediastinal-disorders-tumors", "sec-mediastinal-disorders"),
        ("sec-perioperative-pulmonary-medicine", "sec-perioperative-pulmonary"),
        ("sec-non-infectious-pneumonia-mimics", "sec-pneumonia-mimics"),
    ],
    "respirology/respiratory_pharmacology_inhalers.qmd": [
        ("sec-pulmonary-comorbidity-drug-adjustments", "sec-pulmonary-drug-adjustments"),
    ],
    "gastroenterohepatology/hepatic_gi_drug_dosing_adjustments.qmd": [
        ("sec-nephro-diuretics-pharmacology", "sec-diuretics-pharma"),
    ],
}

print("=== 1. PERBAIKAN @sec-... ===")
for rel_path, pairs in sec_fixes.items():
    p = Path(rel_path)
    text = p.read_text(encoding="utf-8")
    total = 0
    for old_id, new_id in pairs:
        pattern = rf"(?<![A-Za-z0-9_-])@{re.escape(old_id)}(?![A-Za-z0-9_-])"
        text, n = re.subn(pattern, f"@{new_id}", text)
        total += n
        print(f"  {rel_path}: @{old_id} -> @{new_id} ({n}x)")
    if total > 0:
        p.write_text(text, encoding="utf-8")

# 2. Perbaiki on.exit(par(op)) di fig-braking-phenomenon
print("\n=== 2. PERBAIKAN @fig-braking-phenomenon ===")
p_diur = Path("nephrology/diuretics_renal_pharmacology.qmd")
t_diur = p_diur.read_text(encoding="utf-8")
old_block = (
    'op <- par(mfrow = c(2, 1), mar = c(3.6, 4.6, 2.8, 1.2), family = "sans")\n'
    'on.exit(par(op))'
)
new_block = 'par(mfrow = c(2, 1), mar = c(3.6, 4.6, 2.8, 1.2), family = "sans")'
if old_block in t_diur:
    p_diur.write_text(t_diur.replace(old_block, new_block, 1), encoding="utf-8")
    print("  FIXED: on.exit(par(op)) dihapus di nephrology/diuretics_renal_pharmacology.qmd")
else:
    # Antisipasi line-ending CRLF (\r\n) di Windows
    old_block_crlf = old_block.replace("\n", "\r\n")
    if old_block_crlf in t_diur:
        p_diur.write_text(t_diur.replace(old_block_crlf, new_block, 1), encoding="utf-8")
        print("  FIXED (CRLF): on.exit(par(op)) dihapus di nephrology/diuretics_renal_pharmacology.qmd")
    else:
        print("  PERIKSA MANUAL: pola on.exit(par(op)) tidak ditemukan persis")

# 3. Tutup blok mermaid yang lupa ditutup di 2 file guideline_updates
print("\n=== 3. PERBAIKAN BLOK MERMAID GUIDELINE UPDATES ===")
for mfile in [
    "guideline_updates/tb_hiv_updates.qmd",
    "guideline_updates/cardiology_updates.qmd",
]:
    pm = Path(mfile)
    tm = pm.read_text(encoding="utf-8")
    fence_count = len(re.findall(r"(?m)^```", tm))
    if fence_count % 2 == 1:
        pm.write_text(tm.rstrip() + "\n```\n", encoding="utf-8")
        print(f"  FIXED: penutup ``` ditambahkan di akhir {mfile}")
    else:
        print(f"  OK: jumlah fence di {mfile} sudah genap ({fence_count})")

# 4. Cek apakah semua file target sudah terdaftar di _quarto.yml
print("\n=== 4. CEK KEBERADAAN FILE TARGET DI _quarto.yml ===")
yml = Path("_quarto.yml").read_text(encoding="utf-8")
targets = [
    "cardiology/atrial_fibrillation_svt.qmd",
    "cardiology/pericardial_myocardial_disease.qmd",
    "nephrology/kidney_replacement_therapy.qmd",
    "endocrinology/thyroid_function_emergencies.qmd",
    "gastroenterohepatology/cirrhosis_portal_hypertension.qmd",
    "respirology/tuberculous_pleurisy.qmd",
    "respirology/pulmonary_nodules_benign_malignant.qmd",
    "respirology/other_pulmonary_tumors.qmd",
    "respirology/mediastinal_disorders_tumors.qmd",
    "respirology/perioperative_pulmonary_medicine.qmd",
    "respirology/non_infectious_pneumonia_mimics.qmd",
    "respirology/pulmonary_comorbidity_drug_adjustments.qmd",
    "nephrology/diuretics_renal_pharmacology.qmd",
]
missing_in_yml = [t for t in targets if t not in yml]
if missing_in_yml:
    print("  BELUM ADA DI _quarto.yml:")
    for m in missing_in_yml:
        print(f"    - {m}")
else:
    print("  SEMUA 13 file target sudah terdaftar di _quarto.yml.")
