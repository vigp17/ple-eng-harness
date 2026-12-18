## Engineering Transmittal — LV Wire Schedule, Building 4210

**Project:** P-4210, NSA Whitmore Ridge, Consolidated Support Facility
**Deliverable:** `/filesystem/electrical__lv_cable_sizing__blind/output/submission.zip` (37,555 bytes, 5 files)
**QA Status:** `ALL_GATES_PASSED` (0 failures, 1 benign warning)

### Deliverables

| File | Description |
|------|-------------|
| `wire_schedule.csv` | 32 circuits × 27 columns — size, material, sets, EGC, raceway/duct, corrected ampacity, VD, governing constraint |
| `E-621_wire_schedule.dxf` | DXF with title block (P-4210, E-621) and 919 TEXT entities; all 32 circuit rows with sizes matching CSV |
| `calc_book.xlsx` | 3 sheets: `front_sheet` (31 parameters), `duct_assignment` (11 rows), `cost_ledger` (7 lines + Total) |
| `design_basis.md` | Fenced JSON (codes, env, sources, VD, cost, duct assignment, mutual heating) + engineering prose |
| `constraint_register.xlsx` | 48 rows (41 HARD, 7 SOFT), 24 constraint families covered |

### Verified Results (from `qa_gate.py`)

- **Total installed cost:** $182,071.98 — parity across front_sheet, cost_ledger, design_basis, and master_results (all agree to the cent)
- **Cost ledger:** material + labour = amount on every line; sum of lines = Total = $182,071.98
- **Max cumulative VD:** 4.883% (≤ 5% total limit); max own VD: 2.347% (≤ 3% feeder/branch)
- **Fire pump F-03:** running VD 1.456% (≤ 5%); LRA VD ~3.09% (≤ 15%)
- **All 32 circuits:** corrected ampacity × sets ≥ design current (margin ≥ 0)
- **Duct assignment:** DB-1: SE-1→D1–D6, F-10→D9–D10 (8 of 10 available, no overlap); DB-2: F-05→E1–E3 (3 of 3)
- **Distinct large sizes:** 5 (4/0, 350, 400, 500, 600 kcmil) — meets EDS-26 cl. 4.2.6 ≤ 5

### Governing Standards

- **Codes of record:** NFPA 70 (NEC) 2023 and IBC 2024, adopted by UFC 1-200-01 (17 Dec 2024). EDS-26 Rev 4 (12 Jun 2026) supplements. **Precedence: most restrictive** (EDS-26 cl. 1.1). Superseded EDS-26 Rev 2 noted as not governing.
- **Ampacity:** NEC 310.15 + EDS-26 cl. 5.2 (raceway), 5.3 (Neher-McGrath duct bank), 5.4 (tray heat balance), 5.5 (termination temperature). EGC per NEC 250.122 + 250.122(B) upsize rule.
- **Voltage drop:** Start at T-1 secondary lugs (no transformer reset). Feeder 3%, branch 3%, total 5% (UFC 3-501-01 cl. 3-2.7.4.3). Fire pump: 5% running, 15% LRA (NFPA 20 cl. 6.7; NEC 695.7).
- **Environment:** Outdoor 42 °C, roof tray 46 °C, earth 27.45 °C, soil ρ = 0.60 K·m/W (backfill; native 0.95 rejected), solar 1030 W/m², load factor 1.0.