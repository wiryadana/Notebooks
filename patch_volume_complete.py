#!/usr/bin/env python3
"""
Automatically inserts all 9 Tier 1-3 comprehensive volume-status blocks into
volume_status_assessment.qmd (or volume_status.qmd) with a .bak3 backup.

Usage on Windows cmd.exe:
    python3 patch_volume_complete.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

BLOCK_1 = r"""#### Resource-Limited & Alternative Bedside Dynamic Surrogates

When invasive arterial lines, calibrated cardiac output monitors, or apical 5-chamber acoustic windows (LVOT-VTI) are unavailable—a frequent reality in Indonesian EDs, wards, and COPD/post-laparotomy ICUs—validated low-cost or alternative-window dynamic surrogates preserve diagnostic accuracy during a Passive Leg Raise (PLR):

| Dynamic Surrogate | Bedside Acquisition | Positive Cutoff | Diagnostic Accuracy & Practical Caveats |
| :--- | :--- | :--- | :--- |
| **Pulse-Oximeter Perfusion Index ($\Delta\text{PI}$-PLR)** [@beurton_2019] | Read continuous **PI** (AC/DC ratio) on a standard pulse oximeter before and 60 s after PLR | **$\Delta\text{PI} > +9\%$** | **Sens 91%, Spec 79%, AUROC 0.89** for $\Delta\text{CO} > 10\%$ (least significant change 1.2%). Zero extra cost; unreliable in severe vasoconstriction, hypothermia, or motion artifact. |
| **Capillary Refill Time Response ($\Delta\text{CRT}$-PLR)** [@jacquet_lagreze_2019] | Standardized glass-slide CRT before and at 60 s of PLR | **CRT shortening $\ge 27\%$** | **Sens 87%, Spec 100%, AUROC 0.94** for predicting peripheral perfusion improvement after 500 mL fluid bolus. Directly links macro-preload to microcirculation. |
| **Common Carotid Artery Doppler ($\Delta\text{CF-VTI}$ / $\Delta\text{CBF}$ / cCFT)** [@kearney_2022] | Linear probe over common carotid artery before and during PLR | **$\Delta\text{CBF} \ge 20\%$** or **$\Delta\text{CF-VTI} \ge 11\%$** | Carotid blood flow $\ge 20\%$ yields **Sens 94%, Spec 86%** (CF-VTI $\ge 11\%$ AUROC 0.87). Avoid in significant carotid stenosis or arrhythmias without multi-beat averaging. |
| **Subcostal RVOT-VTI ($\Delta\text{RVOT-VTI}$-PLR)** | Phased-array subcostal short-axis view above pulmonary valve before and at 60 s of PLR | **$\Delta\text{RVOT-VTI} \ge 15\%$** | Rescue echo window when hyperinflated lungs (COPD/PEEP), obesity, or chest dressings prevent apical 5-chamber LVOT-VTI acquisition. |

: Low-cost and alternative-window dynamic surrogates for fluid responsiveness during Passive Leg Raising (PLR). {#tbl-lowcost-dynamic .striped .hover tbl-colwidths="[22,26,18,34]"}"""

BLOCK_2 = r"""#### Quantitative Venous Stasis Indices, Common Femoral Vein ("Quick VExUS"), and Reproducibility

Standard ordinal VExUS grading (Grades 0--3) can miss partial decongestion responses and faces technical barriers in obese, post-laparotomy, or tachycardic patients. Four refinements improve bedside precision [@koratala_2024]:

| Parameter / Adjunct | Formula or Bedside Definition | Clinical Threshold & Advantage | Key Technical / Interpretive Pitfall |
| :--- | :--- | :--- | :--- |
| **Renal Venous Stasis Index (RVSI)** [@iida_2016] | $\text{RVSI} = \dfrac{\text{Duration of absent venous flow}}{\text{Total cardiac cycle duration}}$ | Continuous scale ($0$ to $1$); **$\text{RVSI} > 0.50$** tracks severe renal congestion and captures gradual diuretic response before categorical VExUS grade shifts | Lowest individual inter-rater reliability among VExUS vessels ($\kappa \approx 0.32$, ICC $0.48$) due to small interlobar vessel caliber and respiratory motion. |
| **Hepatic Venous Stasis Index (HVSI)** | $\text{HVSI} = \dfrac{\text{HV stasis/reversal time}}{\text{Total HV cardiac cycle time}}$ | Quantifies duration of hepatic venous stasis/reversal; correlates with RAP, BNP, and cardiac events | Distorted by severe tricuspid regurgitation (systolic reversal independent of volume) and cirrhosis (blunted phasicity). |
| **Common Femoral Vein (CFV) Doppler ("Quick VExUS")** | Linear probe over inguinal CFV at end-expiration (avoid excess probe compression) | Normal: continuous respirophasic flow. **Cardiophasic pulsatility** or **retrograde velocity $> 10$ cm/s** predicts **$\text{CVP} > 12$ mmHg** (Sens 80.5%, Spec 71.2%) | Rapid 30-second alternative when abdominal dressings, bowel gas, or tense ascites block hepatic/renal views; invalid in proximal DVT, severe venous insufficiency, or pelvic mass. |
| **Serial $\Delta\text{VExPLUs}$ / VExLUS Trajectory** | Paired longitudinal tracking of **VExUS grade + LUS B-lines** (admission vs. 48--72 h / pre-discharge) | Tracks both right-sided visceral and left-sided pulmonary decongestion dynamically; residual ultrasound congestion persists in ~40% of clinically "dry" discharges | Single static scan at admission is less actionable than serial trajectory after diuretics or ultrafiltration. |

: Quantitative venous congestion indices, Common Femoral Vein Doppler, and serial multi-organ POCUS tracking. {#tbl-vexus-quantitative .striped .hover tbl-colwidths="[21,26,27,26]"}

* **Operator Reproducibility & Breath-Hold Artifact:** Multicenter validation shows substantial inter-rater reliability for overall VExUS grade ($\kappa = 0.71$, ICC $0.83$), which **improves markedly when simultaneous 3-lead ECG tracing is displayed** ($\kappa = 0.75$, ICC $0.86$ with ECG vs. $\kappa = 0.42$, ICC $0.59$ without ECG). **Critical bedside pitfall:** Instructing a patient to take a deep breath and hold it frequently triggers an inadvertent **Valsalva maneuver**, transiently raising intrathoracic/intra-abdominal pressure and creating **false-positive hepatic/portal pulsatility**—always acquire waveforms during quiet end-expiration [@koratala_2024]."""

BLOCK_3 = r"""#### Right--Left Ventricular Filling Pressure Discordance ("Mismatch Matrix")

Bedside JVP, IVC, and VExUS primarily interrogate **right-sided filling pressure (RAP)**, whereas orthopnea and lung ultrasound B-lines reflect **left-sided filling pressure (PCWP)**. While RAP and PCWP move concordantly in ~75% of heart failure patients, **21--25% exhibit discordant filling pressures**—a pattern that **physical examination alone cannot reliably distinguish** and that carries worse renal and survival outcomes [@campbell_2011; @grodin_2015]:

| Filling Pressure Phenotype | Right Side (RAP / JVP / VExUS) | Left Side (PCWP / LUS B-Lines / $E/e'$) | Clinical Prototype & Management Trap |
| :--- | :--- | :--- | :--- |
| **Concordant High (~55--60%)** | Elevated (high JVP, VExUS 2--3) | Elevated (bilateral B-lines, $E/e' > 14$) | Classic biventricular ADHF; decongest aggressively while monitoring perfusion. |
| **Discordant Left-Predominant ("Compensated RV", ~10--15%)** | Normal / Low (flat JVP, IVC $< 2.0$ cm) | **Markedly Elevated** (diffuse B-lines, flash edema) | Acute ischemic LV failure, severe aortic/mitral regurgitation, hypertensive flash pulmonary edema. **Trap:** Normal JVP/IVC falsely reassures the clinician while the lungs flood; rely on **LUS + FoCUS**. |
| **Discordant Right-Predominant ("Right--Left Equalizer", ~10--15%)** | **Markedly Elevated** (JVP high, VExUS 2--3, ascites) | Normal / Low (A-profile LUS) | Pulmonary hypertension, severe TR, RV infarction, constrictive pericarditis. **Trap:** Disproportionately high RAP/PCWP ratio predicts **congestive AKI and high mortality** [@grodin_2015]; aggressive blind diuresis can collapse LV preload—consider early RHC if refractory. |

: Right-versus-left ventricular filling pressure discordance patterns demonstrating why multi-organ POCUS must pair LUS (left) with IVC/VExUS (right) [@campbell_2011; @grodin_2015]. {#tbl-rl-discordance .striped .hover tbl-colwidths="[22,22,22,34]"}"""

BLOCK_4 = r"""* **Calf Bioimpedance Spectroscopy (cBIS) & Pre-Test BIA Standardization:** Because limbs generate $> 90\%$ of whole-body electrical resistance despite holding only ~30% of body water (whereas the trunk holds ~70% of volume with only ~10% of resistance), **whole-body BIA underestimates truncal fluid** (ascites, pleural effusions). **Calf BIS (cBIS)** monitors continuous intradialytic calf extracellular resistance ($R_0/R_t$): flattening of the curve over 20 minutes signals completion of interstitial calf fluid removal and objective attainment of dry weight. **Standardization caveat:** Ingesting isotonic or hypotonic fluids **within 1--2 hours prior to BIA** alters ionic conductivity and distorts ECW, TBW, and fat-mass estimates; standardize measurements post-voiding, supine for 5--10 minutes, and fasting from recent large fluid loads (`BIA_exam.qmd`)."""

BLOCK_5 = r"""### 4.4 Pocket Bedside Volume, Natriuretic, and Osmolarity Formulas

When advanced monitors are unavailable, seven validated bedside equations turn routine vitals, CBC, chemistry, and spot urine assays into quantitative hemodynamic tools:

| Formula / Test | Equation / Protocol | Actionable Threshold | Clinical Application & Core Caveat |
| :--- | :--- | :--- | :--- |
| **Proportional Pulse Pressure (PPP)** [@stevenson_1989] | $\text{PPP} = \dfrac{\text{SBP} - \text{DBP}}{\text{SBP}} \times 100\%$ | **$\text{PPP} \le 25\%$** | **Sens 91%, Spec 83%** for low cardiac index ($\text{CI} \le 2.2\text{ L/min/m}^2$); objective bedside separator of **Cold** vs. **Warm** ADHF profiles. Less specific in severe aortic stenosis or rigid arteries. |
| **Strauss Plasma Volume Change ($\Delta\text{ePVS}$)** [@testani_2010] | $\Delta\text{ePVS} (\%) = 100 \times \dfrac{\text{Hb}_1}{\text{Hb}_2} \times \dfrac{1 - \text{Hct}_1}{1 - \text{Hct}_2} - 100$ | **Negative $\Delta\text{ePVS}$** = hemoconcentration (intravascular contraction) | Only serial Hb/Hct equation validated against radioisotope dilution; tracks effective decongestion in ADHF (invalidated by acute bleeding or RBC transfusion). |
| **Duarte Instantaneous ePVS** [@duarte_2015] | $\text{ePVS (mL/g)} = \dfrac{100 \times (1 - \text{Hct})}{\text{Hb}}$^a^ | **$> 5.5\text{ mL/g}$** signals expanded plasma volume | Rapid single-draw prognostic congestion estimate in chronic/acute HF; confounded by severe anemia or polycythemia. |
| **Furosemide Stress Test (FST)** [@chawla_2013] | **1.0 mg/kg IV** (loop-naive) or **1.5 mg/kg IV** (prior loop exposure) in euvolemic early AKI (Stage 1--2) | **2-hour UOP $< 200$ mL** | Predicts progression to **KDIGO Stage 3 AKI / RRT** (**AUROC 0.87**, Sens 87%, Spec 84%). Must confirm adequate intravascular volume *before* FST; replace urine losses mL-for-mL if not volume overloaded. |
| **Diuretic Efficiency & NRPE** [@mullens_2019] | **DE:** $\Delta\text{Weight (kg)}$ or UOP per 40 mg IV furosemide.<br>**NRPE:** predicts 6 h total $\text{Na}^+$ output from 2 h spot $\text{U}_{\text{Na}}$ + $\text{U}_{\text{Cr}}$ | Low DE or predicted 6 h $\text{U}_{\text{Na}} < 50\text{--}70$ mmol | Identifies early diuretic resistance without timed 6-hour urine collections; triggers immediate loop doubling or sequential nephron blockade. |
| **Khajuria--Krahn Osmolarity (ESPEN Geriatrics)** [@hooper_2015; @volkert_2019] | $\text{Osm (mOsm/L)} = 1.86(\text{Na}^+ + \text{K}^+) + 1.15(\text{Gluc}) + \text{Urea} + 14$^b^ | **$> 295$:** impending dehydration (Sens 85%)<br>**$> 300$:** current dehydration | **ESPEN gold-standard screening equation** for older adults ($\ge 65$ y); outperforms physical signs and urine specific gravity across diabetic and CKD elders. |
| **Free Water Deficit (FWD) & Corrected $\text{Na}^+$** [@harrison_2022] | $\text{FWD (L)} = \text{TBW} \times \left(\dfrac{\text{Na}^+}{140} - 1\right)$<br>$\text{Na}_{\text{corr}} = \text{Na}_{\text{meas}} + 1.6 \times \dfrac{\text{Gluc}_{\text{mg/dL}} - 100}{100}$^c^ | Cap chronic $\text{Na}^+$ correction at **$\le 8\text{--}10$ mEq/L per 24 h** | Essential in hypernatremic water-loss dehydration and DKA/HHS; FWD estimates only *existing* deficit and excludes ongoing insensible/renal losses. |

: Pocket bedside quantitative formulas for cardiac output screening, plasma volume kinetics, tubular reserve, diuretic response, and osmolar dehydration. {#tbl-pocket-formulas .striped .hover tbl-colwidths="[18,30,20,32]"}

^a^ Enter Hct as a decimal (e.g., 0.36) and Hb in g/dL.
^b^ All variables in **mmol/L** ($\text{Glucose}_{\text{mmol/L}} = \text{mg/dL} \div 18$; $\text{Urea}_{\text{mmol/L}} = \text{BUN}_{\text{mg/dL}} \div 2.8$).
^c^ Use a correction factor of **2.4** (instead of 1.6) when serum glucose exceeds **400 mg/dL**; TBW factor = 0.6 (young men), 0.5 (young women / older men), 0.45 (older women)."""

BLOCK_6 = r"""### 6.4 Non-Sepsis Acute Resuscitation Scenarios & Geriatric Dehydration

Beyond sepsis and dengue, four high-frequency internal medicine scenarios carry distinct volume-assessment rules where legacy "aggressive fluid" habits cause preventable harm:

| Clinical Syndrome | Typical Volume Deficit / Physiology | Evidence-Based Resuscitation & Monitoring Standard | High-Yield Pitfall to Avoid |
| :--- | :--- | :--- | :--- |
| **Acute Pancreatitis (WATERFALL RCT)** [@de_madaria_2022] | Splanchnic capillary leak & retroperitoneal third-spacing | **Moderate Lactated Ringer's:** **1.5 mL/kg/h** (give **10 mL/kg bolus** *only* if clinically hypovolemic); reassess hematocrit, BUN, creatinine, and LUS at 12, 24, 48 h | Legacy aggressive protocols (20 mL/kg bolus + 3 mL/kg/h) **tripled fluid overload (20.5% vs. 6.3%)** without reducing severe pancreatitis or necrosis [@de_madaria_2022]. |
| **DKA & HHS** [@umpierrez_2024] | Osmotic diuresis causing massive ECF + free-water loss (**DKA ~6 L**; **HHS ~9--10 L**) | Initial isotonic crystalloid (15--20 mL/kg in hour 1, then 250--500 mL/h guided by **corrected $\text{Na}^+$** and hemodynamics); switch to 0.45% NaCl if corrected $\text{Na}^+$ is normal/high | In patients with **coexisting HF or CKD/ESKD**, blind DKA fluid protocols trigger flash pulmonary edema; titrate strictly with **LUS B-lines + IVC/VExUS**. |
| **Major Burns ($\ge 20\%$ TBSA)** | Profound glycocalyx injury and burn-wound edema peaking at 12--24 h | **Modified Brooke (2 mL/kg/%TBSA)** or **Parkland (4 mL/kg/%TBSA)** of Ringer's Lactate (half in first 8 h from *time of burn*)—used strictly as a **starting rate**, then titrated hourly to **UOP 0.5 mL/kg/h** | Chasing formula targets despite brisk UOP causes **"fluid creep"**, pulmonary edema, and **abdominal compartment syndrome (ACS)** (monitor bladder IAP). |
| **Geriatric Low-Intake Dehydration ($\ge 65$ y)** [@fortes_2015; @volkert_2019] | **Water-loss** (hyperosmolar, plasma Osm $> 295\text{--}300$ mOsm/kg) vs. **water-and-solute loss** (BUN/Cr $> 20$) | Screen with **ESPEN Khajuria--Krahn calculated osmolarity ($> 295$ mOsm/L)** [@hooper_2015]; **saliva osmolality** (AUROC 0.76) detects both dehydration types when available [@fortes_2015] | **Urine color, urine specific gravity, and skin turgor FAIL in older adults (AUROC 0.49--0.57)** due to age-related decline in renal concentrating capacity (mean dehydrated USG ~1.017) [@fortes_2015]. Note also that a **12-hour fast** concentrates urine without reducing true plasma volume. |

: Evidence-based acute volume resuscitation standards in non-sepsis emergencies and geriatric low-intake dehydration. {#tbl-acute-nonsepsis .striped .hover tbl-colwidths="[20,24,28,28]"}

* **Dynamic Monitoring in Elderly Septic Shock ($\ge 65$ Years):** Despite age-related arterial stiffening (reduced elastin, increased collagen), controlled-ventilation **PPV (optimal cutoff 13.5%, Sens 81.8%, Spec 87.0%)** and **SVV (cutoff 11.5%, Sens 81.8%, Spec 87.0%)** retain strong accuracy for fluid responsiveness in older ICU patients, and **$E_{a,\text{dyn}}$** remains valid for predicting MAP response [@monge_garcia_2014]. Because older myocardium has lower diastolic compliance, enforce stricter LUS/VExUS fluid-tolerance checks after every 250--500 mL bolus."""

BLOCK_7 = r"""#### Structured ADHF Pre-Discharge "Safe-to-Discharge" Multimodal Checklist

Roughly 35--40% of ADHF patients discharged as clinically "dry" retain subclinical pulmonary or visceral congestion—the single strongest driver of 30-day readmission [@mullens_2019]. Aim to satisfy **all five domains** prior to discharge:

| Discharge Domain | Target "Safe-to-Discharge" Criterion | Action If Unmet |
| :--- | :--- | :--- |
| **1. Clinical Score** | **EVEREST Score $< 2$**; JVP $< 8$ cm $\text{H}_2\text{O}$; absent orthopnea/bendopnea [@ambrosy_2013] | Continue IV/combination diuresis for 24--48 h. |
| **2. Multi-Organ POCUS** | **LUS:** $< 15$ B-lines (28-zone) or $< 2$ positive zones; **VExUS Grade 0--1** (or DUCS $< 2$) [@beaubien_souligny_2020] | Do *not* discharge on unchanged regimen; intensify natriuresis or arrange 72 h POCUS clinic follow-up. |
| **3. Biomarkers & Hemoconcentration** | **NT-proBNP drop $\ge 30\%$** from admission; falling **CA-125** trend; **negative Strauss $\Delta\text{ePVS}$** (late hemoconcentration) [@testani_2010; @mcdonagh_2021] | Re-evaluate occult right-sided or serosal congestion (ascites/pleural effusion). |
| **4. Oral Diuretic Transition** | **$\ge 24$ hours stable weight and net-even/negative balance** on the intended home **oral** loop diuretic dose + GDMT (including SGLT2i) [@mcdonagh_2023] | Avoid discharging directly from IV furosemide without verifying oral bioavailability. |
| **5. Renal & Electrolyte Safety** | Stable Cr (accept benign pseudo-WRF if decongested), $\text{K}^+$ 4.0--5.0 mEq/L, $\text{Mg}^{2+} \ge 2.0$ mg/dL, SBP safe for GDMT | Replete electrolytes and schedule 7-day outpatient metabolic panel. |

: Multimodal pre-discharge readiness checklist to prevent residual congestion and early ADHF rehospitalization. {#tbl-adhf-discharge .striped .hover tbl-colwidths="[22,42,36]"}"""

BLOCK_8 = r"""* **Peritoneal Dialysis (CAPD / APD) Nuances:** Unlike hemodialysis patients, peritoneal dialysis patients **do not experience intradialytic hypotension (IDH) or cramping** to signal over-ultrafiltration; consequently, **silent chronic hypervolemia** is highly prevalent and often masked by normal physical exams. Evaluate PD volume status by integrating: (1) **Peritoneal Equilibration Test (PET)** membrane transport status (high transporters rapidly lose glucose osmotic gradient and require **icodextrin** for long dwells), (2) residual urine output preservation, (3) **LUS B-lines**, and (4) **BIA/BCM Overhydration**—always performing BIA with an **empty peritoneal cavity** (or subtracting known dwell volume) to avoid dialysate-induced truncal conductivity bias [@flythe_2020]."""

BLOCK_9 = r"""#### Remote, Wearable, and Implantable Congestion Monitors (Frontiers in Chronic HF)

Because subclinical **hemodynamic congestion** (rising pulmonary artery and left atrial pressures) precedes overt weight gain and dyspnea by **2--3 weeks**, outpatient remote monitoring technologies bridge the gap between clinic visits:

| Technology / Platform | Measured Signal & Cutoffs | Clinical Evidence & Role | Practical Limitations |
| :--- | :--- | :--- | :--- |
| **CardioMEMS (Implantable PA Sensor)** [@abraham_2011] | Wireless pulmonary artery diastolic/mean pressure transmitted daily from home | **CHAMPION** & **GUIDE-HF** trials showed significant reductions in HF hospitalizations across HFrEF and HFpEF by triggering preemptive diuretic/vasodilator titration | Invasive right-heart catheter implantation, high cost, limited availability in Southeast Asia. |
| **ReDS Vest (Remote Dielectric Sensing)** [@amir_2017] | Non-invasive radar-derived dielectric coefficient quantifying % lung fluid (**normal: 20--35%**) | Correlates with CT lung fluid and PCWP; **SMILE RCT** showed 48% per-protocol reduction in HF readmissions when guiding pre-discharge/clinic decongestion | Sensitive to chest wall habitus/morbid obesity, pleural effusions, and pneumonia (non-cardiogenic fluid). |
| **CIED Multisensor (HeartLogic / OptiVol)** [@boehmer_2017] | Integrated ICD/CRT-D sensors: **S3 heart sound**, intrathoracic impedance, respiratory rate, night HR, activity | **MultiSENSE** study detected impending HF decompensation with **70% sensitivity** and a median **34-day lead time** before hospitalization | Restricted to patients already meeting ICD/CRT-D indications; isolated impedance alerts (OptiVol alone) have high false-positive rates. |
| **Non-Invasive Wearable CPM Patches (CONGEST-HF)** | External chest patch capturing S3 acoustic energy, thoracic impedance, tidal volume, and single-lead ECG | Emerging implant-free monitoring across HFrEF, HFpEF, and hemodialysis cohorts; correlates longitudinally with LUS B-lines and UF volume | Awaiting large outcome-powered RCTs; dependent on patient adherence and skin-electrode contact. |

: Contemporary implantable, CIED-integrated, and wearable remote congestion monitoring platforms. {#tbl-remote-congestion .striped .hover tbl-colwidths="[22,25,29,24]"}"""


def find_qmd() -> Path:
    for name in ("volume_status_assessment.qmd", "volume_status.qmd"):
        p = Path(name)
        if p.exists():
            return p
    raise FileNotFoundError("Neither volume_status_assessment.qmd nor volume_status.qmd found.")


def insert_before_once(text: str, anchor: str, block: str, guard: str, label: str) -> str:
    if guard in text:
        print(f"  [SKIP] {label} ({guard} already present)")
        return text
    if anchor in text:
        print(f"  [OK] {label}")
        return text.replace(anchor, block + "\n\n" + anchor, 1)
    print(f"  [WARN] {label} (anchor not found; paste manually)")
    return text


def insert_after_once(text: str, anchor: str, block: str, guard: str, label: str) -> str:
    if guard in text:
        print(f"  [SKIP] {label} ({guard} already present)")
        return text
    if anchor in text:
        print(f"  [OK] {label}")
        return text.replace(anchor, anchor + "\n\n" + block, 1)
    print(f"  [WARN] {label} (anchor not found; paste manually)")
    return text


def main() -> int:
    qmd_path = find_qmd()
    backup = qmd_path.with_suffix(qmd_path.suffix + ".bak3")
    shutil.copy2(qmd_path, backup)
    print(f"Target : {qmd_path}\nBackup : {backup}\n")

    text = qmd_path.read_text(encoding="utf-8")

    # Safety cleanup for any leftover 2$\times$2 math syntax
    for bad in (r"2$\times$2", r"$2 \times $2"):
        if bad in text:
            text = text.replace(bad, "2x2")
            print(f"  [FIX] Replaced '{bad}' -> '2x2'")

    text = insert_before_once(
        text, "### 2.4 Standardized Ward/ICU Reporting Templates",
        BLOCK_1, "#tbl-lowcost-dynamic", "Blok 1 (Low-Cost Dynamic Surrogates)"
    )
    text = insert_before_once(
        text, "#### Lung Ultrasound (LUS)",
        BLOCK_2, "#tbl-vexus-quantitative", "Blok 2 (RVSI/HVSI, CFV Quick VExUS, Reproducibility)"
    )
    text = insert_before_once(
        text, "### 3.2 Chest Radiography (CXR)",
        BLOCK_3, "#tbl-rl-discordance", "Blok 3 (Right-Left Discordance Matrix)"
    )
    text = insert_after_once(
        text, "despite tissue edema [@boorsma_2020].",
        BLOCK_4, "Calf Bioimpedance Spectroscopy (cBIS)", "Blok 4 (cBIS & Pre-Test BIA Standardization)"
    )
    text = insert_before_once(
        text, "---\n\n## 5. Integrated Clinical & Multimodal Scoring Systems",
        BLOCK_5, "#tbl-pocket-formulas", "Blok 5 (Section 4.4 Pocket Bedside Formulas)"
    )
    text = insert_before_once(
        text, "---\n\n## 7. Chronic Volume Overload",
        BLOCK_6, "#tbl-acute-nonsepsis", "Blok 6 (Section 6.4 Pancreatitis/DKA/Burns/Geriatrics)"
    )
    text = insert_before_once(
        text, "### 7.2 CKD Stage 5",
        BLOCK_7, "#tbl-adhf-discharge", "Blok 7 (ADHF Pre-Discharge Checklist)"
    )
    text = insert_before_once(
        text, "### 7.3 Decompensated Cirrhosis",
        BLOCK_8, "Peritoneal Dialysis (CAPD / APD) Nuances", "Blok 8 (CAPD Volume Assessment)"
    )
    text = insert_before_once(
        text, "### 8.3 Master Ward Mnemonics",
        BLOCK_9, "#tbl-remote-congestion", "Blok 9 (Remote/Implantable Congestion Monitors)"
    )

    qmd_path.write_text(text, encoding="utf-8")
    print(f"\nDone! Append the 15 new BibTeX entries to references.bib, then run `quarto render`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
