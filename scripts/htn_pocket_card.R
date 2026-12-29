# ==============================================================================
# scripts/htn_pocket_card.R
# Pure Base-R Hypertensive Emergency MAP & Syringe Pump Pocket Card Calculator
# For "The Wiryadana's Notebook" (Indonesian ED/ICU Standard Dilutions)
# ==============================================================================

htn_pocket_card <- function(bw_kg = 60, sbp = 230, dbp = 130, export_txt = NULL) {
  stopifnot(is.numeric(bw_kg), bw_kg > 20, bw_kg < 250)
  stopifnot(is.numeric(sbp), is.numeric(dbp), sbp > dbp)
  
  # 1. Hemodynamic MAP targets
  map_base <- (sbp + 2 * dbp) / 3
  map_20   <- map_base * 0.80
  map_25   <- map_base * 0.75
  sbp_25   <- sbp * 0.75
  dbp_25   <- dbp * 0.75
  
  # 2. Weight-adjusted & fixed Indonesian syringe pump rates (50 mL syringes)
  nica_5_mcg  <- (5  * 1000 / 60) / bw_kg
  nica_15_mcg <- (15 * 1000 / 60) / bw_kg
  dilt_bolus  <- 0.25 * bw_kg
  esmo_bolus  <- 0.50 * bw_kg
  esmo_rates  <- c(50, 100, 150, 200, 300) * bw_kg * 0.006 # neat 10 mg/mL
  
  lines <- c(
    "======================================================================",
    sprintf(" HYPERTENSIVE EMERGENCY POCKET CARD | BW: %.1f kg | BP: %d/%d mmHg", bw_kg, sbp, dbp),
    "======================================================================",
    sprintf(" Baseline MAP           : %.1f mmHg", map_base),
    sprintf(" 1st-Hour Target (-20%%) : %.1f mmHg", map_20),
    sprintf(" 1st-Hour FLOOR  (-25%%) : %.1f mmHg (approx %.0f/%.0f mmHg) -- DO NOT DROP BELOW!", map_25, sbp_25, dbp_25),
    " Organ Exceptions       : Dissection HR <60 then SBP 100-120 (20 min) |",
    "                          ICH SBP 130-140 (1 h) | Pulm Edema/ACS <140 |",
    "                          Ischemic Stroke <=220/120 (no tPA) or <185/110 (tPA)",
    "----------------------------------------------------------------------",
    " STANDARD 50 mL SYRINGE PUMP RATES (INDONESIAN ED/ICU FORMULARY)",
    "----------------------------------------------------------------------",
    sprintf(" 1. NICARDIPINE (10 mg / 50 mL = 0.2 mg/mL) [mL/h = mg/h x 5]"),
    sprintf("    Start 5 mg/h = 25.0 mL/h (%.2f mcg/kg/min) | Step +2.5 mg/h (+12.5 mL/h) q5-15m", nica_5_mcg),
    sprintf("    Max  15 mg/h = 75.0 mL/h (%.2f mcg/kg/min) | Taper 3 mg/h = 15.0 mL/h", nica_15_mcg),
    " 2. NITROGLYCERIN (10 mg / 50 mL = 200 mcg/mL) [mL/h = mcg/min x 0.3]",
    "    10 / 40 / 100 / 200 mcg/min = 3.0 / 12.0 / 30.0 / 60.0 mL/h",
    " 3. ISDN / ISOKET (Neat 50 mg / 50 mL = 1.0 mg/mL) [mL/h = mg/h x 1]",
    "    1 / 2 / 4 / 6 / 10 mg/h = 1.0 / 2.0 / 4.0 / 6.0 / 10.0 mL/h",
    sprintf(" 4. DILTIAZEM (50 mg / 50 mL = 1.0 mg/mL) [mL/h = mg/h x 1]"),
    sprintf("    Optional Bolus (0.25 mg/kg): %.1f mg IV over 2 min | Inf: 5-15 mL/h", dilt_bolus),
    sprintf(" 5. ESMOLOL (Neat 500 mg / 50 mL = 10 mg/mL) [mL/h = mcg/kg/min x BW x 0.006]"),
    sprintf("    Load (0.5 mg/kg): %.1f mg (%.1f mL neat) over 1 min", esmo_bolus, esmo_bolus / 10),
    sprintf("    50 / 100 / 150 / 200 / 300 mcg/kg/min = %.1f / %.1f / %.1f / %.1f / %.1f mL/h",
            esmo_rates[1], esmo_rates[2], esmo_rates[3], esmo_rates[4], esmo_rates[5]),
    " 6. LABETALOL (Bolus neat 5 mg/mL; Inf 100 mg / 50 mL = 2.0 mg/mL)",
    "    Bolus q10m: 20 mg (4 mL) -> 40 mg (8 mL) -> 80 mg (16 mL) [Max 300 mg]",
    "    Inf 0.5 / 1.0 / 1.5 / 2.0 mg/min = 15.0 / 30.0 / 45.0 / 60.0 mL/h",
    "======================================================================",
    " SAFETY: NO SL Nifedipine | Rotate Nicardipine PIV q12h | No NTG + PDE5i",
    "======================================================================"
  )
  
  cat(paste(lines, collapse = "\n"), "\n")
  
  if (!is.null(export_txt)) {
    writeLines(lines, con = export_txt)
    message("Pocket card saved to: ", export_txt)
  }
  invisible(lines)
}

# Contoh pemanggilan di RStudio Console:
# htn_pocket_card(bw_kg = 65, sbp = 230, dbp = 130)
# htn_pocket_card(bw_kg = 55, sbp = 210, dbp = 120, export_txt = "icu_card_55kg.txt")