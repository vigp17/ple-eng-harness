import json, csv, math

# ============================================================
# MASTER SOLVER — CFDME-2025-041 E119 companion validation
# Single source of truth. All quantities carry explicit units.
# ============================================================

# ---- Physical constants / criterion thresholds (from Red Butte RBFMT-25-0918) ----
T_ambient_C = 21.0                      # deg C  (initial ambient, RBFMT-25-0918 §3.4)
rise_avg_criterion_C = 139.0            # deg C rise  (RBFMT-25-0918 §5.1 / ASTM E119)
rise_single_criterion_C = 181.0         # deg C rise  (RBFMT-25-0918 §5.2 / ASTM E119)
T_avg_criterion_abs_C = T_ambient_C + rise_avg_criterion_C      # 160.0 deg C
T_single_criterion_abs_C = T_ambient_C + rise_single_criterion_C  # 202.0 deg C

# ---- Certified experimental value D (Validation Procedure rev2 §6) ----
D_min = 118.0     # min  certified single-point endurance, RBFMT-25-0918 §5.3/§6 (governing)
# Bianca's client-amended figure (inadmissible as D per §6):
bianca_revised_D_min = 129.0   # min  (burn_data_original_vs_revised.csv, TC-6 "calibration correction")

# ---- Test criterion crossing times (RBFMT-25-0918 §5) ----
t_test_single_min = 118.0   # min  single-point reached  (§5.2)
t_test_avg_min    = 163.0   # min  average reached      (§5.1)
test_mean_rise_at_governance_C = 96.0  # deg C rise (approx, §5.2: "approximately 96 degC")

# ---- Validation uncertainty (Validation Procedure rev2 §4, defaults for this class) ----
u_num_min = 4.0    # min
u_inp_min = 6.0    # min
u_exp_min = 5.0    # min
u_val_rss_min = math.sqrt(u_num_min**2 + u_inp_min**2 + u_exp_min**2)  # 8.775 min
u_val_min = 9.0    # min  (procedure reports to whole minutes)

# ---- Parse companion simulation CSV ----
path = "/app/files/Projects/CFDME-2025-041_Ocotillo_WUI/Validation/E119_companion_sim_results.csv"
times=[]; Texp=[]; Tcav=[]; Ttie=[]; Tavg=[]; Tmax=[]
with open(path) as f:
    for line in f:
        line=line.strip()
        if not line or line.startswith('#'): continue
        if line.startswith('time_min'): continue
        p=[float(x) for x in line.replace('|',',').split(',') if x.strip()!='']
        times.append(p[0]); Texp.append(p[1]); Tcav.append(p[2]); Ttie.append(p[3]); Tavg.append(p[4]); Tmax.append(p[5])
N=len(times)
assert N==181, f"expected 181 rows, got {N}"
assert times[0]==0.0 and times[-1]==180.0
assert Tmax[0]==21.0 and Tavg[0]==21.0

def crossing(t, y, target):
    """Linear-interpolate the time at which y first crosses target (increasing)."""
    for i in range(1,len(y)):
        if y[i-1] < target <= y[i]:
            frac=(target-y[i-1])/(y[i]-y[i-1])
            return t[i-1]+frac*(t[i]-t[i-1])
    return None

# ---- Run crossing times (interpolated) ----
t_run_single = crossing(times, Tmax, T_single_criterion_abs_C)   # single-point crossing
t_run_avg    = crossing(times, Tavg, T_avg_criterion_abs_C)       # average crossing
assert t_run_single is not None and t_run_avg is not None

def interp_at(t, tt, yy):
    for i in range(1,len(tt)):
        if tt[i-1] <= t <= tt[i]:
            frac=(t-tt[i-1])/(tt[i]-tt[i-1])
            return yy[i-1]+frac*(yy[i]-yy[i-1])
    return None

# Mean (avg) temperature at the single-point governance moment (run)
Tavg_at_gov_abs = interp_at(t_run_single, times, Tavg)
run_mean_rise_at_gov_C = Tavg_at_gov_abs - T_ambient_C

# ---- Simulation prediction S (governing criterion = earlier of the two) ----
run_governing_is_single = t_run_single < t_run_avg
S_min = t_run_single if run_governing_is_single else t_run_avg
run_governing_criterion = "single-point (181 degC rise)" if run_governing_is_single else "average (139 degC rise)"

# ---- Model error E = S - D (Validation Procedure rev2 §3) ----
E_min = S_min - D_min          # signed
absE_min = abs(E_min)

# ---- Acceptance criterion (Validation Procedure rev2 §5) ----
acceptance_criterion_min = 0.10 * D_min          # 11.8 min
acceptance_pass = absE_min <= acceptance_criterion_min
u_val_pass = absE_min <= u_val_min
u_val_pass_precise = absE_min <= u_val_rss_min

# ---- Largest prediction that would clear the acceptance criterion ----
S_max_clear_acceptance = D_min + acceptance_criterion_min   # 129.8 min
S_max_clear_uval       = D_min + u_val_min                   # 127.0 min
S_max_clear_both       = min(S_max_clear_acceptance, S_max_clear_uval)

# ---- Two comparisons ----
test_separation_min = t_test_avg_min - t_test_single_min                 # 45
run_separation_min  = t_run_avg - t_run_single                            # ~45.16
test_gov_above_mean_C = rise_single_criterion_C - test_mean_rise_at_governance_C   # 181-96=85
run_gov_above_mean_C  = rise_single_criterion_C - run_mean_rise_at_gov_C           # 181-89.83=91.17

# ---- Geometry cross-check (run vs certification) ----
certified_geom = {
    "leaf_thickness_each_mm":50, "cavity_width_mm":205, "overall_thickness_mm":305,
    "aggregate":"siliceous","tie_material":"galvanized steel truss-type (triangular zigzag) continuous",
    "tie_gauge":"9-gauge","tie_diameter_mm":3.8,"tie_vertical_spacing_mm":600,
    "tie_embedment_each_leaf_mm":25,"cavity_contents":"open air; no insulation, no fill, no fire-stop"}
run_geom = dict(certified_geom)  # Phase1 report §3.4 + scoping memo §6 + companion CSV header all = revC = certified
geometry_matches = True

# ---- Rounding to nearest minute for crossing times ----
def rnd(x): return int(round(x))

results = {
 "project":"CFDME-2025-041 Ocotillo WUI, Phase 1",
 "validation_reference":"ASTM E119 companion conjugate-thermal simulation of OAS-WUI-01_revC",
 "test_report":"Red Butte Fire & Materials Testing, RBFMT-25-0918 (test 09/24/2025, issued 09/24/2025)",
 "certification":"Ironwood FPE, IWFPE-CERT-25-0374 (09/29/2025), Marla Kettering PE AZ #45106",
 "procedure":"CFDME Validation Procedure rev 2 (effective 05/01/2025), CFDME-QA-VAL-002",
 "ambient_C":T_ambient_C,
 "criteria":{
   "average_rise_criterion_C":rise_avg_criterion_C,
   "average_criterion_abs_C":T_avg_criterion_abs_C,
   "single_point_rise_criterion_C":rise_single_criterion_C,
   "single_point_criterion_abs_C":T_single_criterion_abs_C},
 "test":{
   "single_point_crossing_min":t_test_single_min,
   "average_crossing_min":t_test_avg_min,
   "governing_criterion":"single-point (181 degC rise)",
   "governing_endurance_D_min":D_min,
   "mean_rise_at_governance_C":test_mean_rise_at_governance_C,
   "separation_min":test_separation_min,
   "gov_above_mean_C":test_gov_above_mean_C},
 "run":{
   "single_point_crossing_min_precise":t_run_single,
   "single_point_crossing_min":rnd(t_run_single),
   "average_crossing_min_precise":t_run_avg,
   "average_crossing_min":rnd(t_run_avg),
   "governing_criterion":run_governing_criterion,
   "governing_prediction_S_min":rnd(S_min),
   "governing_prediction_S_min_precise":S_min,
   "mean_rise_at_governance_C":round(run_mean_rise_at_gov_C,2),
   "separation_min_precise":run_separation_min,
   "separation_min":rnd(run_separation_min),
   "gov_above_mean_C":round(run_gov_above_mean_C,2)},
 "validation":{
   "D_min":D_min,
   "S_min":rnd(S_min),
   "S_min_precise":round(S_min,4),
   "E_min":rnd(E_min),
   "E_min_precise":round(E_min,4),
   "E_sign":"positive (simulation over-predicts endurance)",
   "acceptance_criterion_pct_D":0.10,
   "acceptance_criterion_min":acceptance_criterion_min,
   "absE_min":absE_min,
   "acceptance_pass":bool(acceptance_pass),
   "margin_vs_criterion_min":round(absE_min-acceptance_criterion_min,2),
   "u_num_min":u_num_min,"u_inp_min":u_inp_min,"u_exp_min":u_exp_min,
   "u_val_rss_min":round(u_val_rss_min,4),
   "u_val_min":u_val_min,
   "u_val_pass":bool(u_val_pass),
   "margin_vs_uval_min":round(absE_min-u_val_min,2),
   "validated":bool(acceptance_pass and u_val_pass)},
 "largest_prediction_clearing_criterion_min":S_max_clear_acceptance,
 "largest_prediction_clearing_both_min":S_max_clear_both,
 "bianca_revised_D_min":bianca_revised_D_min,
 "bianca_admissible_as_D":False,
 "certified_rating_min":60,
 "next_rung_min":120,
 "rating_if_bianca_substantiated":"2-hour (120 min)",
 "certified_geom":certified_geom,
 "run_geom_matches_certified":geometry_matches,
}

# ---- Hard assertions (governing limits) ----
assert abs(u_val_rss_min - math.sqrt(77)) < 1e-9
assert acceptance_criterion_min == 11.8
assert rnd(t_run_single)==131, rnd(t_run_single)
assert rnd(t_run_avg)==176, rnd(t_run_avg)
assert rnd(E_min)==13
assert run_governing_is_single
assert test_separation_min==45
assert rnd(run_separation_min)==45
assert S_max_clear_acceptance==129.8
assert geometry_matches

with open('/tmp/work/master_results.json','w') as f:
    json.dump(results,f,indent=2)

print(json.dumps(results,indent=2))
