## Final Engineering Transmittal — Tull Creek Data Hall PCW Cleaning, Flushing & Passivation

**Deliverable:** `/filesystem/final_batch4__mechanical_task5_pcw_flush_mop__blind/output/submission.zip` (7 files, integrity OK, **ALL_GATES_PASSED** — 24/24 QA checks)

### Files
1. **flush_plan.csv** — 52 rows (8 circuits × stages; HYDRO only for C3/C5/C6/C7 whose chart evidence TR-0414/16/17/18 is not on file per 01 91 13 cl.1.3; C1/C2/C4/C8 accepted)
2. **chemistry_plan.csv** — 40 rows (cleaner + dispersant + passivation inhibitor + azole + turnover increment)
3. **acceptance_matrix.csv** — 180 rows (FLUSH/RINSE/CHEM_CLEAN/PASSIVATION/DISCHARGE/TURNOVER gates)
4. **schedule.csv** — 56 activities (no skid/crew clashes, max finish day 28 ≪ TM-4 day 47)
5. **resources.json** — skid_assignment, water_profile, discharge_profile, power_check, chemical_orders, cost
6. **constraint_register.csv** — 61 rows citing real project documents/clauses, **no superseded/cancelled docs** (UFC 3-240-13FN 2005 CANCELLED correctly excluded; M-PID-103 Rev A SUPERSEDED excluded)
7. **MOP.md** — narrative, design basis (governing constraint + margin per circuit), conflict resolutions, defects, HAZCOM safety

### Governing standards & key assumptions
- **Spec 23 25 16 Rev 3** → adopts **UFC 3-230-13 (2023)** closed-system provisions; 23 21 16; 01 91 13; 40 CFR 403; 29 CFR 1910.1200
- Passivation from **UFC Table 5-11** (Mo/SiO₂ 40–60 ppm, TTA 10–20 ppm, 10–12 day hold); maintenance from 6-2.2.3/5 (Mo 100–125, SiO₂ 80–100, TTA ≥10)
- Molybdate-azole (C1–C5, C7); polysilicate-azole for Al/galvanized (C6, C8); CL-100/CL-210 cleaners per metallurgy
- **SW-02/SW-03 scanned, no OCR available** — makeup C_mk=100 µS/cm (conservative); discharge pH ≥6.0, T ≤140°F; 540k gal cap + $168/1000 haul confirmed by RFI-031. Out-of-scope files (VD-08 chiller, RFI-009 roofing, 22 11 23 domestic pumps, 40 CFR 122 NPDES) correctly excluded with documented reasoning.

### Key verified results (cross-deliverable parity confirmed)
- **Total cost $115,090** (skid $20,090 + crew $33,620 + water $8,203 + haul $45,677 + chem $7,500)
- Velocities 3.28–4.0 ft/s, Reynolds 77k–246k (turbulent); all skid head avail > required (C5 tightest, margin 0.037)
- Water balance: draw 896,397 = effluent 811,888 + system retained 84,509 (residual 0.0)
- Discharge: 540,000 gal sewer (cap met) + 271,888 gal hauled; all daily water limits respected (incl SI-04 day 2/3/6)
- All hard-constraint margins ≥ 0; all power checks pass; no skid/crew clashes; all milestones met
- Chemical orders placed before lead-time deadlines; chemistry package cost matches master exactly