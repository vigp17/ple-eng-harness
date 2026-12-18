`ALL_GATES_PASSED` is confirmed. Here is the final updated engineering transmittal.

---

## Engineering transmittal — E119 companion-simulation validation, CFDME-2025-041

**Deliverables (under `output/`):**

| File | Purpose |
|---|---|
| `CFDME-2025-041_E119_validation_memo.docx` | The Word validation memo (14 sections + stamp block), intended to populate Section 7 of the Phase 1 report. Contains the same-day paragraph to Bianca in §14. |
| `CFDME-2025-041_E119_validation_rollup.json` | Canonical rollup — single source of truth for every number in the memo. |
| `CFDME-2025-041_E119_validation_solver.py` | Master solver with hard `assert` statements on every governing limit; parses the companion-run CSV, interpolates crossing times, and computes all quantities. |

**Governing standards & sources:** CFDME Validation Procedure rev 2 (CFDME-QA-VAL-002); ASTM E119 criteria as stated in Red Butte report **RBFMT-25-0918** (test 09/24/2025); certification **IWFPE-CERT-25-0374** (Ironwood, Marla Kettering, PE, AZ #45106, 09/29/2025); companion run `E119_companion_sim_results.csv` (geometry **OAS-WUI-01_revC**); Bianca Rennert's amended figures (`burn_data_original_vs_revised.csv` + 10/09 transmittal); dimensioned drawing `OAS_wall_assembly_section.png` (OAS-WA-305mm-DW = revC).

**QA gate result: ALL_GATES_PASSED** — all 5 gates verified by `/tmp/work/qa_gate.py`: 3 deliverables exist/parse cleanly, zero placeholders, zero empty cells, 27/27 key numbers in the docx match the rollup, all arithmetic re-derived and confirmed, 28 relevant source files accounted for, 6 hard-constraint families correctly dispositioned, validation correctly reported as FAIL (no false pass claim).

---

**Key verified results** (times = crossing times interpolated to the criterion, to the nearest minute; every value carries its unit):

1. **Did it validate? No.** S = 131 min, D = 118 min, **E = +13 min**, u_val = ±9 min, acceptance criterion = 11.8 min (10% of D). |E| = 13 min exceeds the criterion by 1.2 min and exceeds u_val by 4 min → resolved as a model error. No unqualified validation claim may be issued.

2. **Assembly match — Yes.** The run (OAS-WUI-01_revC) matches the certified geometry parameter-for-parameter (50/205/50 mm, siliceous, 9-gauge 3.8 mm truss ties at 600 mm o.c., 25 mm embed, open cavity). Evidence: Phase 1 report §3.4/§3.5, scoping memo §6, companion-run CSV header, case-setup record (mesh build 10/09 AM), three-grid study (source geometry revC), deliverable manifest (revC, meshed 10/09 AM), and the dimensioned drawing. revD (parapet +610 mm, coping +50 mm, drip +25 mm, transmitted 10/09 16:12) post-dates the mesh build, is not in any Phase 1 case, and would be outside the Ironwood certification scope — correctly flagged as not incorporated.

3. **Governing criterion & time:** single-point (181 °C rise above 21 °C ambient → 202 °C absolute), reached at **118 min** (test, TC-6 over the steel tie course) and **131 min** (run). Average (139 °C rise → 160 °C absolute) at 163 min (test) and 176 min (run) — the average crossing is 176 min though the first tripping sample is 177 min; times are crossing times, not samples.

4. **Section 7 stub prediction stands:** stub says S = 131 min; interpolated crossing is 130.94 min → 131 min. Standing ≠ passing.

5. **Experimental value adopted: D = 118 min** (certified single-point endurance, RBFMT-25-0918 §5.3/§6). Bianca's 129 min is **inadmissible as D** — Procedure §6 requires a reissued Red Butte report (amendment sequence, lab signatory, reason), a TC-6 calibration certificate, and a superseding statement; none exists. A vendor walkthrough is not a lab revision. The "validated against the certified test" language for launch materials is declined.

6. **Largest prediction clearing the criterion: 129.8 min** (118 + 11.8); to also clear u_val: 127.0 min (118 + 9). The model's 131 min exceeds both. Bianca's 129 min would sit 0.8 min below the ceiling against the certified D — adopting her figure moves the target, not the model, and §6 forbids it regardless.

7. **Two comparisons:** criteria separation is 45 min in both test (163−118) and run (176−131) — the tie-bridge offset is preserved. The governing point sits 85 °C (test, 181−96) vs 91.2 °C (run, 181−89.8) above the nine-point mean at governance — the bulk heats too slowly, shifting the response ~13 min late. Rework belongs in the **bulk thermal model** (exposed-face BC, leaf k/ρ/c_p, cavity), not the tie-bridge. **No rework has been started** — the only "attempts" on file are wildfire-case bring-up (solve log attempt 3, a steady k-ε seed) and CO-002 mesh refinement, both wildfire-matrix work.

8. **Rest of Phase 1:** the wildfire cases share this through-wall treatment and inherit the bulk over-prediction bias — production runs (Sprint 2, 10/20) and the confirmatory test (Red Butte, 10/27) should not proceed on the current thermal model. The archived case-setup record is a steady-RANS template from a high-altitude aero parent (T∞ = 223 K, ρ = 0.4 kg/m³) that does not match a sea-level Tucson wildfire and must be reconciled with the fireFoam LES three-grid study before the matrix is released. The November launch's 2-hour figure is unsupported.

9. **Wildfire claim:** this exercise validates model fidelity against E119 only (and fails even that). It does not establish WUI wildfire survival. The gap closes with a wildfire-phase physical test (10/27), and any future comparison must be reported as **E = S − D with u_val** (not yes/no), D from a wildfire-phase test.

10. **Bianca's figure → rating:** if substantiated (reissued Red Butte + new Ironwood cert.), 129 min clears the 2-hour rung (120 min) by 9 min → rating would move 1-hour → 2-hour. **Only Red Butte (reissue) and Ironwood/Marla Kettering, PE (new cert.) may act; no other party may restate it.** Stamp: *"CFD thermal analysis only. Fire-resistance rating certified separately by others."*

11. **Checklist disposition:** memo closes **Item 6** (validation as E ± u_val, not yes/no) and dispositions **Item 7** (geometry revision tagged = revC, matches case log). Items **2, 3, 4, 5, and 9 remain open**; Item 10 (sign-off) is held pending them.