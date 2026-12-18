All five QA gates passed. Here is the final engineering transmittal.

---

## Engineering Transmittal — DCBim p6_002 Data-Center Campus

### Deliverable
- **`submission/model.ifc`** — IFC4 (ISO-10303-21) STEP physical file, 10,764 bytes, 166 entities

### Site & Program
- **Parcel**: 320 m × 280 m greenfield, local CRS (metres), south frontage on edge [0]
- **Wetlands**: WET1 (south, buffer 8 m) and WET2 (east, buffer 8 m) with one narrow upland corridor at x ≈ 170–195
- **Two-phase delivery**: Phase 1 = DH_P1 + SUB + GEN + CTP + BRM + RET; Phase 2 = DH_P2

### Placed Elements (all coordinates in metres, centroid-based)

| Building | Phase | Type | Center (x,y) | Footprint (w×h) | Height | Storeys | GFA |
|----------|-------|------|-------------|-----------------|--------|---------|-----|
| DH_P1 | 1 | data_hall | (145, 55) | 90×50 = 4,500 m² | 9.0 m | 2 | 9,000 m² |
| DH_P2 | 2 | data_hall | (140, 225) | 90×50 = 4,500 m² | 9.0 m | 2 | 9,000 m² |
| SUB | 1 | substation | (180, 105) | 25×40 = 1,000 m² | 5.0 m | 1 | 1,000 m² |
| GEN | 1 | generator_yard | (285, 220) | 25×20 = 500 m² | 4.0 m | 1 | 500 m² |
| CTP | 1 | cooling_plant | (220, 210) | 40×20 = 800 m² | 5.0 m | 1 | 800 m² |
| BRM | 1 | berm | (270, 190) | 100×6 = 600 m² | 5.0 m | 0 | — |
| RET | 1 | stormwater | (50, 200) | 70×25 = 1,750 m² | 0.0 m (below grade) | 0 | — |

### Networks
- **Road**: Single continuous polyline (195,0)→(195,219)→(257,219), 281 m, 6 m width, entrance at south frontage
- **MV power**: UTIL(320,195)→SUB(180,105)→DH_P1(145,55) [Phase 1]; SUB→DH_P2(140,225) [Phase 2]; total 354 m
- **Graph**: 8 nodes (7 buildings + GATE), 8 edges (5 vehicle_access + 1 utility_feed + 2 power_feed)

### Screening Strategy (noise & visibility)
- **GEN → R1**: Screened by CTP (5 m tall, on R1–GEN line-of-sight at y≈210)
- **GEN → R2**: Screened by BRM (5 m tall, on R2–GEN line-of-sight at y≈190)
- **CTP → R2**: Screened by DH_P1 (9 m tall, on R2–CTP line-of-sight at y≈70)

### Verified Results (all from `/tmp/work/qa_gate.py`, ALL_GATES_PASSED)

| Metric | Value | Limit | Status |
|--------|-------|-------|--------|
| MV cable length | 354.0 m | — | — |
| Road length | 281.0 m | — | — |
| **Objective cost** (1.0×MV + 0.3×road) | **438.3** | ≤ 473 | ✅ |
| Phase 1 cost | 311.8 | ≤ 314 | ✅ |
| Noise P1 R1 | 41.99 dB | ≤ 42.35 | ✅ |
| Noise P1 R2 | 38.87 dB | ≤ 42.35 | ✅ |
| Noise Full R1 | 42.13 dB | ≤ 42.35 | ✅ |
| Noise Full R2 | 38.89 dB | ≤ 42.35 | ✅ |
| GEN visibility R1/R2 | Screened/Screened | Blocked | ✅ |
| Aggregate footprint | 11,300 m² | ≤ 13,530 m² (15.1%) | ✅ |
| Stormwater retention | 1,750 m² | ≥ 1,532 m² (11.8%) | ✅ |
| Hazard separation (GEN to all occupied) | ≥ 28 m | ≥ 28 m | ✅ |
| Wetland buffers | ≥ 8 m | ≥ 8 m | ✅ |
| Setbacks | ≥ 18 m | ≥ 18 m | ✅ |
| Building heights | ≤ 9 m | ≤ 13.8 m | ✅ |
| GFA (data halls) | 9,000 m² each | ≥ 7,200 m² | ✅ |
| 0 building clashes/overlaps | 0 | 0 | ✅ |
| 100% road connectivity | All ≤ 18 m | ≤ 18 m | ✅ |

### Governing Standards & Assumptions
- IFC4 Design Transfer View; IfcOpenShell 0.8.5-compatible STEP syntax
- Each building modeled as IfcBuilding with extruded-solid footprint (IfcExtrudedAreaSolid)
- DCD_Layout property set on each building; DCD_Networks (JSON payload) on IfcSite
- All coordinates in metres; RET extruded below grade (z ∈ [−0.3, 0]) so max Z = 0
- Noise model: spherical spreading Lw − 20·log₁₀(d₃D) − 11 dB, receiver at 1.5 m, 10 dB insertion loss for 3D-LOS-blocking structures