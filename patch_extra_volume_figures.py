#!/usr/bin/env python3
"""
Inserts the 6 newly downloaded CC BY / CC BY-SA figures into
volume_status_assessment.qmd (or volume_status.qmd) without duplicating existing figures.

Usage on Windows cmd.exe:
    python3 patch_extra_volume_figures.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

IMG_DIR = Path("images") / "volume"


def find_qmd() -> Path:
    for name in ("volume_status_assessment.qmd", "volume_status.qmd"):
        p = Path(name)
        if p.exists():
            return p
    raise FileNotFoundError("Neither volume_status_assessment.qmd nor volume_status.qmd found.")


def insert_after_any(text: str, anchors: list[str], block: str, guard_id: str, label: str) -> str:
    if guard_id in text:
        print(f"  [SKIP] {label} ({guard_id} already exists)")
        return text
    for anchor in anchors:
        if anchor in text:
            print(f"  [OK] {label}")
            return text.replace(anchor, anchor + "\n\n" + block, 1)
    print(f"  [WARN] {label} (anchor not found; paste manually)")
    return text


def main() -> int:
    qmd_path = find_qmd()
    backup = qmd_path.with_suffix(qmd_path.suffix + ".bak2")
    shutil.copy2(qmd_path, backup)
    print(f"Target : {qmd_path}\nBackup : {backup}\n")

    text = qmd_path.read_text(encoding="utf-8")

    # 1. Section 1.1: Endothelial Glycocalyx
    if (IMG_DIR / "endothelial_glycocalyx.jpg").exists():
        text = insert_after_any(
            text,
            anchors=[r"$$J_v = K_f \left[ (P_c - P_i) - \sigma (\pi_p - \pi_g) \right]$$"],
            block=(
                "![Schematic architecture of the endothelial surface glycocalyx layer acting as "
                "the primary microvascular barrier opposing capillary fluid extravasation under the "
                "Revised Starling model. Source: MDPI *Current Issues in Molecular Biology* "
                "(PMC11119104, CC BY 4.0).](images/volume/endothelial_glycocalyx.jpg)"
                '{#fig-glycocalyx width="74%"}'
            ),
            guard_id="#fig-glycocalyx",
            label="1. Insert #fig-glycocalyx (Section 1.1)",
        )

    # 2. Section 1.4: ROSE Phases Diagram
    if (IMG_DIR / "rose_phases_diagram.jpg").exists():
        text = insert_after_any(
            text,
            anchors=[
                ': The four-phase ROSE framework for structured fluid stewardship and prevention of iatrogenic fluid accumulation syndrome [@malbrain_2014; @malbrain_2020]. {#tbl-rose-phases .striped .hover tbl-colwidths="[16,24,18,22,20]"}'
            ],
            block=(
                "![Conceptual trajectory of cumulative fluid balance across the four ROSE phases "
                "of fluid stewardship (Resuscitation, Optimization, Stabilization, Evacuation). "
                "Source: MDPI *Journal of Personalized Medicine* (PMC10056120, CC BY 4.0).]"
                '(images/volume/rose_phases_diagram.jpg){#fig-rose-phases width="76%"}'
            ),
            guard_id="#fig-rose-phases",
            label="2. Insert #fig-rose-phases (Section 1.4)",
        )

    # 3. Section 3.1: Integrated Critical Care Ultrasound in Shock
    if (IMG_DIR / "ccu_shock_algorithm.jpg").exists():
        text = insert_after_any(
            text,
            anchors=[
                "reaching **97% specificity** when combined with physical exam [@keller_2009; @jama_rce_volume_2026]."
            ],
            block=(
                "![Integrated multi-organ point-of-care ultrasound framework combining cardiac, "
                "pulmonary, and systemic venous interrogation in acute circulatory shock. "
                "Source: MDPI *Journal of Clinical Medicine* (PMC11432640, CC BY 4.0).]"
                '(images/volume/ccu_shock_algorithm.jpg){#fig-ccu-shock width="78%"}'
            ),
            guard_id="#fig-ccu-shock",
            label="3. Insert #fig-ccu-shock (Section 3.1)",
        )

    # 4 & 5. Section 3.2: CXR VPW + Kerley B Lines
    cxr_extras = []
    if (IMG_DIR / "cxr_vpw_diagram.jpg").exists() and "#fig-cxr-vpw" not in text:
        cxr_extras.append(
            "![Chest radiography landmarks for vascular pedicle width (VPW) and hydrostatic "
            "vascular congestion assessment in heart failure. Source: *Advances in Respiratory "
            "Medicine* (PMC10037625, CC BY 4.0).](images/volume/cxr_vpw_diagram.jpg)"
            '{#fig-cxr-vpw width="70%"}'
        )
    if (IMG_DIR / "cxr_kerley_b.jpg").exists() and "#fig-kerley-b" not in text:
        cxr_extras.append(
            "![Close-up chest radiograph demonstrating horizontal peripheral Kerley B lines "
            "reflecting interlobular septal thickening in hydrostatic pulmonary congestion. "
            "Source: Wikimedia Commons, *Kerley b lines* (CC BY-SA 3.0).]"
            '(images/volume/cxr_kerley_b.jpg){#fig-kerley-b width="64%"}'
        )
    if cxr_extras:
        text = insert_after_any(
            text,
            anchors=[
                '![Chest radiograph demonstrating hydrostatic pulmonary congestion and alveolar-interstitial edema. Source: Wikimedia Commons, *Pulmonary edema* (CC BY-SA 2.0).](images/volume/cxr_pulmonary_edema.jpg){#fig-cxr-congestion width="68%"}',
                'pleural effusions ($> 25$ mmHg).',
            ],
            block="\n\n".join(cxr_extras),
            guard_id="#fig-kerley-b",
            label="4-5. Insert #fig-cxr-vpw & #fig-kerley-b (Section 3.2)",
        )

    # 6. Section 6.3: Dengue Gallbladder Wall Edema Ultrasound
    if (IMG_DIR / "dengue_gb_edema.jpg").exists():
        text = insert_after_any(
            text,
            anchors=[
                'and perihepatic/Morison\'s pouch ascites *hours before* overt Hct elevation or clinical shock.'
            ],
            block=(
                "![Bedside abdominal ultrasound in severe dengue showing marked gallbladder wall "
                'thickening ($> 3$ mm) with layered striated/reticular edema ("honeycomb" appearance) '
                "signaling acute capillary plasma leakage. Source: *The Ultrasound Journal* "
                "(PMC8948308, CC BY 4.0).](images/volume/dengue_gb_edema.jpg)"
                '{#fig-dengue-pocus width="70%"}'
            ),
            guard_id="#fig-dengue-pocus",
            label="6. Insert #fig-dengue-pocus (Section 6.3)",
        )

    qmd_path.write_text(text, encoding="utf-8")
    print(f"\nDone! Updated {qmd_path}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
