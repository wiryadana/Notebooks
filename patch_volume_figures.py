#!/usr/bin/env python3
"""
Automatically inserts/updates all verified local figures and native R chunks
into volume_status_assessment.qmd (or volume_status.qmd) with a .bak backup.

Usage on Windows cmd.exe:
    python3 patch_volume_figures.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

IMG_DIR = Path("images") / "volume"

R_CHUNK_FLUID_COMPARTMENTS = '''```{r}
#| label: fig-fluid-compartments
#| fig-cap: "Human body fluid compartments in a reference 70-kg adult (Panel A: TBW 60% divided into ICF 40% and ECF 20% [interstitial 15% + intravascular plasma 5%]) and the clinical dissociation between Total Body Water (TBW) and Effective Arterial Blood Volume (EABV) across internal medicine states (Panel B)."
#| fig-width: 10
#| fig-height: 4.6
#| dpi: 300

op <- par(no.readonly = TRUE)
on.exit(par(op))
par(mfrow = c(1, 2), mar = c(4.2, 4.2, 3.2, 1.2), bg = "white", col.axis = "#222222", col.lab = "#222222")

# Panel A: Body Fluid Compartments
plot(0, 0, type = "n", xlim = c(0, 100), ylim = c(0.4, 3.8),
     xlab = "Percentage of Lean Body Weight (%)", ylab = "", yaxt = "n",
     main = "A. Normal Fluid Compartments (70-kg Adult)", cex.main = 1.05, bty = "l")

rect(0, 2.9, 60, 3.55, col = "#2b6cb0", border = "white", lwd = 1.5)
rect(60, 2.9, 100, 3.55, col = "#cbd5e0", border = "white", lwd = 1.5)
text(30, 3.22, "TBW: 60% (~42 L)", col = "white", font = 2, cex = 0.85)
text(80, 3.22, "Solids: 40%", col = "#1a202c", font = 2, cex = 0.82)

rect(0, 1.85, 40, 2.5, col = "#3182ce", border = "white", lwd = 1.5)
rect(40, 1.85, 60, 2.5, col = "#ed8936", border = "white", lwd = 1.5)
text(20, 2.17, "ICF: 40%\\n(~28 L)", col = "white", font = 2, cex = 0.80)
text(50, 2.17, "ECF: 20%\\n(~14 L)", col = "white", font = 2, cex = 0.78)

rect(40, 0.8, 55, 1.45, col = "#f6ad55", border = "white", lwd = 1.5)
rect(55, 0.8, 60, 1.45, col = "#c53030", border = "white", lwd = 1.5)
text(47.5, 1.12, "Interstitial\\n15% (~10.5 L)", col = "#1a202c", font = 2, cex = 0.72)
arrows(71, 1.12, 60.5, 1.12, length = 0.08, col = "#c53030", lwd = 1.4)
text(72, 1.12, "Plasma 5%\\n(~3.5 L)", adj = 0, col = "#9b2c2c", font = 2, cex = 0.76)

segments(c(0, 60), 2.9, c(0, 60), 2.5, lty = 3, col = "#718096")
segments(c(40, 60), 1.85, c(40, 60), 1.45, lty = 3, col = "#718096")
axis(2, at = c(1.12, 2.17, 3.22), labels = c("ECF Split", "ICF/ECF", "Total"), las = 1, tick = FALSE, cex.axis = 0.85)

# Panel B: TBW vs EABV Paradox
states <- c("Normal", "Acute\\nHemorrhage", "Congestive\\nADHF", "Cirrhosis /\\nHRS-AKI")
mat <- rbind(
  TBW  = c(100,  75, 135, 140),
  EABV = c(100,  65,  70,  60)
)
barplot(mat, beside = TRUE, names.arg = states, ylim = c(0, 165),
        col = c("#2b6cb0", "#c53030"), border = NA, las = 1,
        ylab = "Relative Volume (% of Normal)",
        main = "B. TBW vs. EABV Clinical Paradox", cex.main = 1.05, cex.names = 0.80)
abline(h = 100, lty = 2, col = "#718096")
legend("topleft", legend = c("Total Body Water (TBW)", "Effective Arterial Blood Volume (EABV)"),
       fill = c("#2b6cb0", "#c53030"), bty = "n", cex = 0.78)
```'''

R_CHUNK_ARTERIAL_PPV = '''```{r}
#| label: fig-arterial-ppv
#| fig-cap: "Simulated arterial line pressure waveform under controlled positive-pressure mechanical ventilation illustrating respiratory pulse pressure variation (PPV). Cyclic increases in intrathoracic pressure during inspiration transiently lower RV preload and subsequently LV stroke volume, producing widening separation between maximal ($PP_{\\\\max}$) and minimal ($PP_{\\\\min}$) pulse pressure when the heart operates on the steep Frank--Starling limb (PPV $\\\\ge$ 12--13%)."
#| fig-width: 9.2
#| fig-height: 4.8
#| dpi: 300

op <- par(no.readonly = TRUE)
on.exit(par(op))
par(mfrow = c(2, 1), mar = c(2.4, 4.5, 2.2, 1.2), oma = c(1.6, 0, 0, 0), bg = "white")

t <- seq(0, 10, by = 0.01)

# Top Panel: Controlled Positive-Pressure Ventilation
paw <- rep(6, length(t))
for (b_start in c(1.0, 6.0)) {
  insp <- (t >= b_start) & (t < b_start + 1.4)
  exp_decay <- (t >= b_start + 1.4) & (t < b_start + 2.4)
  paw[insp] <- 6 + 18 * ((t[insp] - b_start) / 1.4)^0.85
  paw[exp_decay] <- 6 + 18 * exp(-3.5 * (t[exp_decay] - (b_start + 1.4)))
}

plot(t, paw, type = "l", lwd = 2.2, col = "#2b6cb0", ylim = c(0, 29),
     xlab = "", ylab = "Airway Pressure\\n(cmH2O)", xaxt = "n", bty = "l",
     main = "A. Controlled Positive-Pressure Ventilation Cycle (Sinus Rhythm, Vt >= 8 mL/kg)",
     cex.main = 0.98)
polygon(c(t, rev(t)), c(paw, rep(6, length(t))), col = rgb(43/255, 108/255, 176/255, 0.14), border = NA)
abline(h = 6, lty = 3, col = "#718096")
text(1.7, 26.5, "Inspiration (+ITP)", col = "#2b6cb0", font = 2, cex = 0.80)
text(6.7, 26.5, "Inspiration (+ITP)", col = "#2b6cb0", font = 2, cex = 0.80)
text(4.2, 10.5, "Expiration", col = "#4a5568", cex = 0.78)

# Bottom Panel: Arterial Line Waveform with Marked PPV
hr_period <- 0.75
pp_env <- 42 + 7 * sin(2 * pi * (t - 0.65) / 5.0) - 5 * cos(2 * pi * (t - 0.65) / 5.0)
dbp_env <- 60 + 2.5 * sin(2 * pi * (t - 0.65) / 5.0)

art <- numeric(length(t))
for (i in seq_along(t)) {
  ph <- (t[i] %% hr_period) / hr_period
  wave <- if (ph < 0.18) {
    sin(pi * ph / 0.36)^1.3
  } else if (ph < 0.36) {
    1 - 0.45 * ((ph - 0.18) / 0.18)
  } else if (ph < 0.44) {
    0.55 + 0.08 * sin(pi * (ph - 0.36) / 0.08)
  } else {
    0.55 * exp(-2.8 * (ph - 0.44))
  }
  art[i] <- dbp_env[i] + pp_env[i] * wave
}

par(mar = c(3.2, 4.5, 2.2, 1.2))
plot(t, art, type = "l", lwd = 2.0, col = "#c53030", ylim = c(48, 126),
     xlab = "Time (seconds)", ylab = "Arterial Pressure\\n(mmHg)", bty = "l",
     main = "B. Arterial Line Pulse Pressure Variation (Fluid-Responsive Pattern: PPV > 13%)",
     cex.main = 0.98)

arrows(2.38, 63, 2.38, 113, code = 3, length = 0.07, lwd = 1.8, col = "#1a202c")
text(2.50, 119, "PPmax (~50 mmHg)", adj = 0, font = 2, cex = 0.78, col = "#1a202c")

arrows(4.62, 58, 4.62, 92, code = 3, length = 0.07, lwd = 1.8, col = "#9b2c2c")
text(4.74, 98, "PPmin (~34 mmHg)", adj = 0, font = 2, cex = 0.78, col = "#9b2c2c")

rect(6.35, 112, 9.95, 125, col = rgb(1, 1, 1, 0.9), border = "#cbd5e0")
text(8.15, 118.5, "PPV = (PPmax - PPmin) / PPmean x 100%", cex = 0.74, font = 2, col = "#2d3748")
```'''


def find_qmd() -> Path:
    for name in ("volume_status_assessment.qmd", "volume_status.qmd"):
        p = Path(name)
        if p.exists():
            return p
    raise FileNotFoundError("Neither volume_status_assessment.qmd nor volume_status.qmd found in current directory.")


def img_exists(filename: str) -> bool:
    return (IMG_DIR / filename).exists()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if old in text:
        print(f"  [OK] {label}")
        return text.replace(old, new, 1)
    print(f"  [SKIP] {label} (anchor not found or already patched)")
    return text


def insert_after_once(text: str, anchor: str, addition: str, guard_id: str, label: str) -> str:
    if guard_id in text:
        print(f"  [SKIP] {label} ({guard_id} already present)")
        return text
    if anchor in text:
        print(f"  [OK] {label}")
        return text.replace(anchor, anchor + "\n\n" + addition, 1)
    print(f"  [WARN] {label} (anchor text not found)")
    return text


def main() -> int:
    qmd_path = find_qmd()
    backup_path = qmd_path.with_suffix(qmd_path.suffix + ".bak")
    shutil.copy2(qmd_path, backup_path)
    print(f"Target file : {qmd_path}")
    print(f"Backup saved: {backup_path}\n")

    text = qmd_path.read_text(encoding="utf-8")

    # 1. Section 1.1: Replace fluid_compartments.png with native R chunk
    old_fc = (
        '![Distribution of human body fluid compartments across intracellular (ICF) and '
        'extracellular (ECF: interstitial vs. intravascular plasma) spaces. Adapted from '
        'OpenStax Anatomy and Physiology (Wikimedia Commons, CC BY 3.0).]'
        '(images/volume/fluid_compartments.png){#fig-fluid-compartments width="78%"}'
    )
    text = replace_once(text, old_fc, R_CHUNK_FLUID_COMPARTMENTS, "1A. Replace fluid_compartments.png with native R chunk")

    # 1B. Section 1.1: Insert capillary exchange diagram (fluid_compartments.jpg)
    if img_exists("fluid_compartments.jpg"):
        cap_block = (
            '![Microvascular capillary filtration and oncotic--hydrostatic exchange forces '
            'illustrating the classical Starling balance refined clinically by the endothelial '
            'glycocalyx barrier. Source: OpenStax Anatomy and Physiology, *2108 Capillary Exchange* '
            '(Wikimedia Commons, CC BY 3.0).](images/volume/fluid_compartments.jpg)'
            '{#fig-capillary-exchange width="76%"}'
        )
        anchor_1b = (
            "3. **Context-Sensitive Volume Kinetics:** Crystalloids expand plasma volume more "
            "efficiently during hypovolemia (low $P_c$) than during normovolemia or hypervolemia, "
            "where $> 75\\text{--}80\\%$ rapidly shifts into the interstitium."
        )
        text = insert_after_once(text, anchor_1b, cap_block, "#fig-capillary-exchange", "1B. Insert #fig-capillary-exchange")

    # 2. Section 1.3: Update frank_starling_curve.png caption to match Venous return curves.png
    old_fs = (
        '![Frank--Starling preload--stroke volume relationship illustrating the steep '
        'fluid-responsive ascending limb versus the flat fluid-unresponsive plateau where '
        'additional volume raises filling pressures and causes organ congestion. Adapted from '
        'Wikimedia Commons (CC BY-SA).](images/volume/frank_starling_curve.png)'
        '{#fig-frank-starling width="76%"}'
    )
    new_fs = (
        '![Guyton venous return and cardiac function curves illustrating the equilibrium '
        'cardiac output intersection and how shifts in mean systemic filling pressure '
        '($P_{\\text{msf}}$) and right atrial pressure (RAP) alter stroke volume. Source: '
        'Wikimedia Commons, *Venous return curves* (CC BY 4.0).]'
        '(images/volume/frank_starling_curve.png){#fig-frank-starling width="76%"}'
    )
    text = replace_once(text, old_fs, new_fs, "2. Update #fig-frank-starling caption")

    # 3. Section 2.2: Insert JVP waveform & pitting edema
    sec22_blocks = []
    if img_exists("jvp_waveform.png"):
        sec22_blocks.append(
            '![Cardiac cycle (Wiggers) diagram illustrating venous/atrial pressure waves '
            '($a$, $c$, $v$) in relation to ECG timing and ventricular filling pressures. '
            'Source: Wikimedia Commons, *Wiggers Diagram* (CC BY-SA 2.5).]'
            '(images/volume/jvp_waveform.png){#fig-jvp-waveform width="76%"}'
        )
    if img_exists("pitting_edema.jpg"):
        sec22_blocks.append(
            '![Bilateral lower-extremity pitting edema demonstrating dependent interstitial '
            'fluid accumulation (tissue congestion). Source: Wikimedia Commons, *Combinpedal* '
            '(CC BY-SA 3.0).](images/volume/pitting_edema.jpg){#fig-pitting-edema width="64%"}'
        )
    if sec22_blocks:
        anchor_22 = (
            "^a^ Standardized ANDROMEDA-SHOCK CRT uses a glass microscope slide pressed firmly "
            "against the ventral surface of the right index distal phalanx until blanching, held "
            "for 10 seconds, then released while timing color return with a chronometer [@hernandez_2019]."
        )
        text = insert_after_once(text, anchor_22, "\n\n".join(sec22_blocks), "#fig-jvp-waveform", "3. Insert #fig-jvp-waveform & #fig-pitting-edema")

    # 4. Section 2.3: Insert PLR diagram
    if img_exists("plr_outflow_vti.png"):
        plr_block = (
            '![Standardized Passive Leg Raising (PLR) maneuver transitioning from a $45^\\circ$ '
            'semi-recumbent position to horizontal trunk with $45^\\circ$ passive leg elevation '
            'to induce a reversible ~300 mL endogenous preload challenge. Source: Wikimedia Commons, '
            '*Passive Leg Raising test* (CC BY-SA 4.0).](images/volume/plr_outflow_vti.png)'
            '{#fig-plr-maneuver width="76%"}'
        )
        anchor_23 = ': Bedside dynamic tests of preload responsiveness, execution standards, cutoffs, and validity constraints. {#tbl-dynamic-maneuvers .striped .hover tbl-colwidths="[18,30,20,32]"}'
        text = insert_after_once(text, anchor_23, plr_block, "#fig-plr-maneuver", "4. Insert #fig-plr-maneuver")

    # 5. Section 3.1 IVC: Update IVC caption
    old_ivc = (
        '![Longitudinal subcostal point-of-care ultrasound of the inferior vena cava (IVC) '
        'entering the right atrium, demonstrating the anatomical measurement zone caudal to '
        'the hepatic vein confluence. Source: Wikimedia Commons (CC BY / CC BY-SA; see local '
        'attribution manifest).](images/volume/ivc_ultrasound.jpg){#fig-ivc-ultrasound width="72%"}'
    )
    new_ivc = (
        '![Subcostal Doppler ultrasound of the inferior vena cava (IVC) used as the initial '
        'screening gate for right atrial pressure estimation. Source: Wikimedia Commons '
        '(CC BY-SA 3.0; see `images/volume/ATTRIBUTION.md`).](images/volume/ivc_ultrasound.jpg)'
        '{#fig-ivc-ultrasound width="72%"}'
    )
    text = replace_once(text, old_ivc, new_ivc, "5. Update #fig-ivc-ultrasound caption")

    # 6. Section 3.1 VExUS: Insert all 4 VExUS figures (Koratala 2024, CC BY 4.0)
    vexus_blocks = []
    if img_exists("vexus_hepatic_vein.jpg"):
        vexus_blocks.append(
            '![Hepatic vein pulsed-wave Doppler tracing with simultaneous ECG correlating the '
            'retrograde $A$/$V$ waves and antegrade systolic ($S$) and diastolic ($D$) waves '
            'across the cardiac cycle. Source: Koratala et al. (2024), *The Ultrasound Journal* '
            '(PMC11576717, CC BY 4.0).](images/volume/vexus_hepatic_vein.jpg){#fig-vexus-hv width="72%"}'
        )
    if img_exists("vexus_portal_vein.jpg"):
        vexus_blocks.append(
            '![Portal vein pulsed-wave Doppler acquisition demonstrating continuous hepatopetal '
            'flow assessment for calculating the portal vein pulsatility index (PVPI). Source: '
            'Koratala et al. (2024), *The Ultrasound Journal* (PMC11576717, CC BY 4.0).]'
            '(images/volume/vexus_portal_vein.jpg){#fig-vexus-pv width="72%"}'
        )
    if img_exists("vexus_intrarenal_vein.jpg"):
        vexus_blocks.append(
            '![Intrarenal interlobar vessel pulsed-wave Doppler displaying arterial flow above '
            'baseline and venous flow below baseline for evaluating renal parenchymal congestion. '
            'Source: Koratala et al. (2024), *The Ultrasound Journal* (PMC11576717, CC BY 4.0).]'
            '(images/volume/vexus_intrarenal_vein.jpg){#fig-vexus-irv width="72%"}'
        )
    if img_exists("vexus_grading_overview.jpg"):
        vexus_blocks.append(
            '![Stepwise Venous Excess Ultrasound (VExUS) grading system integrating IVC diameter '
            '($\\ge$ 2.0 cm) with hepatic, portal, and intrarenal venous Doppler abnormalities '
            '(Grades 0--3). Source: Koratala et al. (2024), *The Ultrasound Journal* '
            '(PMC11576717, CC BY 4.0).](images/volume/vexus_grading_overview.jpg){#fig-vexus-overview width="82%"}'
        )
    if vexus_blocks:
        anchor_vexus = (
            "* **Grade 3 (Severe Congestion):** IVC $\\ge 2.0$ cm with **two or more** severely "
            "abnormal Doppler patterns (strong predictor of congestive AKI in cardiac cohorts, "
            "$\\text{HR} \\approx 3.69$, and a clear **halt sign** against further fluid boluses) "
            "[@beaubien_souligny_2020]."
        )
        text = insert_after_once(text, anchor_vexus, "\n\n".join(vexus_blocks), "#fig-vexus-hv", "6. Insert 4 VExUS Doppler figures")

    # 7. Section 3.1 LUS: Comment out lung_b_lines_edema.jpg if file does not exist locally
    old_lus = (
        '![Lung point-of-care ultrasound showing multiple confluent vertical hyperechoic '
        'B-lines ("lung rockets") arising from the pleural line, indicating alveolar-interstitial '
        'edema / elevated extravascular lung water. Source: Wikimedia Commons (CC BY / CC BY-SA; '
        'see local attribution manifest).](images/volume/lung_b_lines_edema.jpg)'
        '{#fig-lung-b-lines width="72%"}'
    )
    if not img_exists("lung_b_lines_edema.jpg") and old_lus in text:
        text = replace_once(
            text,
            old_lus,
            f"<!-- Optional B-lines figure commented out because images/volume/lung_b_lines_edema.jpg is not present locally.\n{old_lus}\n-->",
            "7. Comment out missing lung_b_lines_edema.jpg (prevents pdfLaTeX error)",
        )

    # 8A. Section 3.2: Insert CXR pulmonary edema
    if img_exists("cxr_pulmonary_edema.jpg"):
        cxr_block = (
            '![Chest radiograph demonstrating hydrostatic pulmonary congestion and '
            'alveolar-interstitial edema. Source: Wikimedia Commons, *Pulmonary edema* '
            '(CC BY-SA 2.0).](images/volume/cxr_pulmonary_edema.jpg){#fig-cxr-congestion width="68%"}'
        )
        anchor_cxr = (
            '  * Progressive stages: upper-lobe pulmonary venous cephalization (PCWP 12--18 mmHg) '
            '$\\rightarrow$ **Kerley B lines** and peribronchial cuffing (18--25 mmHg) '
            '$\\rightarrow$ alveolar **"bat-wing"** perihilar opacities and bilateral/right-predominant '
            'pleural effusions ($> 25$ mmHg).'
        )
        text = insert_after_once(text, anchor_cxr, cxr_block, "#fig-cxr-congestion", "8A. Insert #fig-cxr-congestion")

    # 8B. Section 3.2: Insert BIVA RXc graph
    if img_exists("biva_rxc_graph.jpg"):
        biva_block = (
            '![Bioelectrical impedance vector analysis (BIVA) $RXc$ tolerance-ellipse framework '
            'illustrating shifts in hydration status (vector length) and body cell mass '
            '(phase angle). Source: Jones et al. (2015), *Critical Care* (PMC4531396, CC BY 4.0).]'
            '(images/volume/biva_rxc_graph.jpg){#fig-biva-rxc width="72%"}'
        )
        anchor_biva = (
            "  * **Bioelectrical Impedance Vector Analysis (BIVA):** Plots height-normalized "
            "resistance ($R/H$) and reactance ($Xc/H$) at 50 kHz on an $RXc$ tolerance-ellipse graph "
            "[@piccoli_1994]. Shortened vector length indicates fluid overload; narrow phase angle "
            "indicates malnutrition/cell-mass loss. In acute dyspnea, shortened resistance "
            "($Ra \\le 39\\,\\Omega$) differentiates AHF with AUC 0.76 (sensitivity 67%, specificity "
            "76%). *Limitations:* Affected by extreme BMI, metallic implants/pacemakers, and "
            "ascites/pleural fluid sequestration (less sensitive to trunk fluid than limb fluid)."
        )
        text = insert_after_once(text, anchor_biva, biva_block, "#fig-biva-rxc", "8B. Insert #fig-biva-rxc")

    # 8C. Section 6.3: Optional Dengue POCUS if downloaded
    dengue_file = next((f for f in ("dengue_gb_edema.jpg", "dengue_gb_edema.png") if img_exists(f)), None)
    if dengue_file:
        dengue_block = (
            f'![Bedside ultrasound demonstrating gallbladder wall thickening / serosal edema '
            f'characteristic of acute capillary plasma leakage. Source: Wikimedia Commons '
            f'(open license; see `images/volume/ATTRIBUTION.md`).](images/volume/{dengue_file})'
            '{#fig-dengue-pocus width="70%"}'
        )
        anchor_dengue = (
            '  * **POCUS Role in Dengue:** Bedside ultrasound detects **gallbladder wall '
            'thickening ($> 3$ mm with layered "honeycomb" edema)**, right-sided pleural effusion, '
            'and perihepatic/Morison\'s pouch ascites *hours before* overt Hct elevation or clinical shock.'
        )
        text = insert_after_once(text, anchor_dengue, dengue_block, "#fig-dengue-pocus", "8C. Insert #fig-dengue-pocus")

    # 9. Section 8.2: Insert native R chunk for Arterial PPV waveform
    anchor_ppv = ': Critical appraisal of invasive and non-invasive hemodynamic devices used in acute ICU and chronic dialysis volume management. {#tbl-hemodynamic-devices .striped .hover tbl-colwidths="[18,22,22,38]"}'
    text = insert_after_once(text, anchor_ppv, R_CHUNK_ARTERIAL_PPV, "label: fig-arterial-ppv", "9. Insert native R chunk #fig-arterial-ppv")

    qmd_path.write_text(text, encoding="utf-8")
    print(f"\nDone! Updated {qmd_path}. Run `quarto render` to verify HTML & PDF output.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
