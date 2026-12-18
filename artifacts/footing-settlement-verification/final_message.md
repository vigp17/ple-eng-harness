`ALL_GATES_PASSED` — 5/5 gates confirmed. Here is the final engineering transmittal.

---

## Verification Memo Transmittal — Item 051 (Block C Spread-Footing Long-Term Settlement)

**Deliverable:** `/filesystem/Thelbridge_Verification_Memo_Item051_BlockC.docx`
(4-page Word memorandum built on the attached Thelbridge form; all five template sections retained; letterhead, To/From/Date/Subject/Cc and signature block preserved. 14,231 bytes.)

**From / To / Cc:** Rahul Nimkar, Geotechnical Reviewer → Adrian Vance, Project Engineer (cc: Rachel Marlbeck, Owner), dated July 20, 2026.

**Basis applied (governing standards/sources):**
- Geotechnical Investigation Report KGI-2024-0417 **Rev.2** (02/14/2025) — §8.1 consolidation equation and Table 8-1; §9.1 directive that the EOR explicitly compute the clay consolidation per footing and reconcile to tolerance.
- Vantree consolidation report **VMT-2025-0109-CON** (ASTM D2435, 01/09/2025) — Cc = 0.28, Cr = 0.045, e₀ = 0.92, σ′₀ = 1,850 psf, σ′ₚ = 1,900 psf (OCR = 1.027), H = 18 ft, double drainage, cv ≈ 4.4×10⁻⁴ cm²/s.
- Spec **31 20 00 Rev.3 §3.6** — tolerances 1.0 in total / 0.5 in differential over 30 ft; §3.6.B no-additional-load until EOR written disposition; §3.6.C immediate reporting approaching tolerance.
- Owner directive 07/06/2026; register convention VERIFIED / VERIFIED WITH COMMENT / **NOT VERIFIED**.

**Key verified results** (computed in `/tmp/work/solve.py`, all hard asserts passed; GIR Table 8-1 reproduced to within rounding; independent recompute from ledger parameters = 5.42 in):
- **The EOR's calculation did not compute the long-term settlement.** CB-GEO-007 Sheet 4 (Consolidation) is blank — verbatim *"Not computed. Serviceability taken from the immediate settlement result on Sheet 3."*
- Immediate (Schmertmann) settlement from Sheet 3 = 0.90 in total / 0.20 in differential — within tolerance, but **not the governing mechanism**.
- **Long-term consolidation (GIR §8.1 equation, q = 900 psf at mid-clay): Sc ≈ 5.42 in** (5.12 in crediting Cr) — **5.4× the 1.0-in total tolerance**; estimated differential ≈ 1.0 in exceeds 0.5 in. Virgin Cc compression governs (σ′f = 2,750 psf ≫ σ′ₚ = 1,900 psf), as the GIR and Vantree both state.
- Time-rate: ~50% in ~13 months, ~90% in ~4.6 years (multi-year process).
- Monitoring (06/26/2026): worst point MP-7 = 0.61 in = 61% of tolerance, under partial (Level-2) load, with an **increasing** round-to-round rate (0.03→0.07 in/round) — corroborating that consolidation is active.

**Disposition: NOT VERIFIED — Item 051 remains Open.** Per Spec 31 20 00 §3.6.B, no additional load is to be applied to the Block C footings until the EOR issues a written disposition. Independent of the 07/22/2026 Level-3 (Blocks A/B) pour hold-point.

**Deliverable required before the item can be closed, and who must produce it:**
1. **EOR — Gregory Nash, PE (Calloway Braddock):** issue **CB-GEO-007 Rev.1** completing the footing-by-footing consolidation settlement (Sheet 4), reconciled to the 1.0/0.5-in tolerances, and — because it exceeds tolerance — set out and re-verify a remedial scheme per GIR §9.1 (enlarge/combine footings, convert to a mat, or deep-foundation alternative). **This is the item that closes Item 051.**
2. **Geotechnical Consultant of Record — Alden Roscombe, PE (Kelbrook):** confirm the parameter application and any revised scheme against the GIR.
3. **Contractor — Rowan Bay Constructors:** continue monitoring and report per §3.6.C; withhold further Block C superimposed load.
4. **Thelbridge — Adrian Vance:** transmit the memo; withhold Block C loading release; re-open verification on receipt of the revised calc.

**QA Gate Result:** `/tmp/work/qa_gate.py` — **ALL_GATES_PASSED** (5/5): G1 deliverable existence & parse integrity (52 paragraphs, template form preserved, no placeholders); G2 spatial N/A (memo, no geometry); G3 numerical parity (15/15 key numbers match master_results.json, GIR Table 8-1 reproduced); G4 100% source-file & constraint coverage (9/9 documents on disk, 6/6 register references cited, 6 governing constraint families registered); G5 regenerate & re-verify (solve.py and build_memo.py both run clean, regenerated docx re-verified).