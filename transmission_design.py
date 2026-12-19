"""
Two-speed transmission for a campus maintenance e-cart
=======================================================
Complete design calculations for the project.

Part A reproduces every calculation in the design doc
"Two-Speed Transmission - Shaft and Bearing Design" (rev 73):
    1  design basis (ratios, output speed and torque, centre distances)
    2  shaft speeds, torques and free-gear slip
    3  gear design (Lewis bending, Buckingham-type wear)
    4  gear mesh forces
    5  shaft reactions and bending moments
    6  ASME code diameters and torsional rigidity
    7  fatigue (DE-Goodman) and yield checks
    8  deflection and slope
    9  torsional twist
    10 first critical speed (Rayleigh)
    11 rolling bearings (life, static safety, rear-bearing position study)
    12 needle bearings for the free gears
    13 keys (doc table)

Part B covers the follow-up checks done after the doc:
    14 gear keys G3 and G6 to standard lengths (Form A correction)
    15 dog-clutch sleeves (preliminary sizing)
    16 bearing change study (using the input's 6205 on the other shafts)

Wherever the doc gives a value, it is printed next to the computed one as
"doc:"; values worked out after the doc are shown as "chat:". Each gets
"ok" or "<-- differs", and a summary is printed at the end.

Units: N, mm, MPa (= N/mm^2); torques are N*mm internally and printed in
N*m; speeds in rpm. Only the Python standard library is used.

Run:  python transmission_design.py
"""

import math
import re

# =============================================================================
# Printing helpers
# =============================================================================
RESULTS = {"ok": 0, "diff": []}  # comparisons with the doc and with the follow-up values


def hdr(title):
    print("\n" + "=" * 92)
    print(title)
    print("=" * 92)


def sub(title):
    print("\n-- " + title)


def note(text):
    print("     " + text)


def _decimals(fmt):
    m = re.search(r"\.(\d+)[fe%]", fmt)
    return int(m.group(1)) if m else 0


def show(label, value, unit="", doc=None, fmt="{:,.2f}", rel=0.01, dp=None, src="doc"):
    """Print a result; if a reference value exists, compare (rounding or 1 %).
    src = "doc" for the design doc, "chat" for values worked out after the doc."""
    line = f"  {label:<48s}{fmt.format(value):>14s} {unit:<7s}"
    if doc is not None:
        if dp is None:
            dp = _decimals(fmt)
        ok = (abs(value - doc) <= 0.5 * 10 ** (-dp) * 1.0001
              or abs(value - doc) <= rel * abs(doc))
        line += f"  {src}: {fmt.format(doc):>12s}  {'ok' if ok else '<-- differs'}"
        if ok:
            RESULTS["ok"] += 1
        else:
            RESULTS["diff"].append((label, value, doc))
    print(line)


# =============================================================================
# 0. INPUT DATA
# =============================================================================
# Motor: 5 kW at 2800 rpm gives the slides' 17.05 N*m
P_MOTOR = 5000.0                                      # W
N_IN = 2800.0                                         # rpm
T_IN = P_MOTOR / (2 * math.pi * N_IN / 60) * 1000     # N*mm (17 052)

# Slide torque-speed table (fixed by the brief)
SLIDE = {
    "low":  dict(n=163.0, T=277.27, F_tractive=1208.17),   # ramp
    "high": dict(n=1407.0, T=32.26, F_tractive=140.14),    # flat
}
ETA = 0.95                     # gearbox efficiency used for output torque

# Materials
SUT, SYT = 600.0, 350.0        # C45 normalised, MPa
E, G_MOD = 207e3, 79.3e3       # MPa
BHN = 450                      # induction-hardened teeth (45-50 HRC)
RHO = 7.85e-6                  # kg/mm^3 (steel)
GRAV = 9810.0                  # mm/s^2

# ASME code shock factors (suddenly applied, minor shock)
KM, KT = 2.0, 1.5

# Gear design factors (Bhandari)
CS = 1.25                      # service factor
SIGMA_B = SUT / 3              # permissible bending stress, 200 MPa
PHI = math.radians(20)         # 20 deg full depth

# Bearings
KA = 1.2                       # load factor, P = ka * Fr
L10H_TARGET = 10_000           # h

# Gears: teeth, module, face width, shaft, axial position x (mm), mounting
GEARS = {
    "G1": dict(z=17, m=3, b=24, shaft="input",   x=102, mount="integral"),
    "G2": dict(z=71, m=3, b=24, shaft="counter", x=102, mount="free"),
    "G3": dict(z=66, m=2, b=20, shaft="input",   x=30,  mount="keyed"),
    "G4": dict(z=66, m=2, b=20, shaft="counter", x=30,  mount="free"),
    "G5": dict(z=88, m=2, b=20, shaft="output",  x=185, mount="free"),
    "G6": dict(z=44, m=2, b=20, shaft="counter", x=185, mount="keyed"),
    "G7": dict(z=71, m=3, b=36, shaft="output",  x=263, mount="free"),
    "G8": dict(z=17, m=3, b=36, shaft="counter", x=263, mount="integral"),
}
for g in GEARS.values():
    g["d"] = g["m"] * g["z"]                 # pitch diameter

# Mesh pairs: (name, driver, driven, gear in which it carries load)
PAIRS = [
    ("Low 1",  "G1", "G2", "low"),
    ("Low 2",  "G8", "G7", "low"),
    ("High 1", "G3", "G4", "high"),
    ("High 2", "G6", "G5", "high"),
]

# Sleeve hub positions (torque enters the shaft here)
X_HUB1, X_HUB2 = 67, 220

# Stepped shaft profiles: (x_start, x_end, diameter)
PROFILE = {
    "input":   [(-60, -8, 20), (-8, 8, 25), (8, 127, 30), (127, 143, 25)],
    "counter": [(-10, 10, 30), (10, 288, 38), (288, 308, 30)],
    "output":  [(147, 167, 40), (167, 288, 45), (288, 308, 40), (308, 400, 38)],
}
SUPPORTS = {"input": (0, 135), "counter": (0, 298), "output": (157, 298)}

# Bearing catalogue (SKF). 6305 and 6207 are used only in the follow-up study.
BRG = {
    "6205": dict(d=25, D=52, B=15, C=14_800, C0=7_800, da_min=30.6),
    "6206": dict(d=30, D=62, B=16, C=20_300, C0=11_200, da_min=None),
    "6306": dict(d=30, D=72, B=19, C=29_600, C0=16_000, da_min=37.0),
    "6208": dict(d=40, D=80, B=18, C=32_500, C0=19_000, da_min=None),
    "6305": dict(d=25, D=62, B=17, C=23_400, C0=11_600, da_min=None),
    "6207": dict(d=35, D=72, B=17, C=27_000, C0=15_300, da_min=None),
}
BEARINGS = [  # name, shaft, x, type
    ("A1", "input", 0, "6205"), ("A2", "input", 135, "6205"),
    ("B1", "counter", 0, "6206"), ("B2", "counter", 298, "6306"),
    ("C1", "output", 157, "6208"), ("C2", "output", 298, "6208"),
]

# Deflection limits
LIM_GEAR_DEFL, LIM_GEAR_SLOPE, LIM_BRG_SLOPE = 0.13, 0.0005, 0.001

# =============================================================================
# PART A - THE DESIGN DOC
# =============================================================================
print(__doc__.split("Run:")[0])
show("Input torque from 5 kW at 2800 rpm", T_IN / 1000, "N*m", 17.05)

# -----------------------------------------------------------------------------
hdr("1. DESIGN BASIS - overall ratios and output points")
i_low_req = N_IN / SLIDE["low"]["n"]
i_low_torque = SLIDE["low"]["T"] / (T_IN / 1000 * ETA)
i_high_req = N_IN / SLIDE["high"]["n"]
show("Required low ratio 2800/163", i_low_req, "", 17.18)
show("Low ratio needed for 277.27 N*m (eta 0.95)", i_low_torque, "", 17.12)
show("Required high ratio 2800/1407", i_high_req, "", 1.99)

ratio = {n: GEARS[dn]["z"] / GEARS[dr]["z"] for n, dr, dn, _ in PAIRS}
i_low = ratio["Low 1"] * ratio["Low 2"]
i_high = ratio["High 1"] * ratio["High 2"]
show("Low gear ratio (71/17)^2", i_low, "", 17.44)
show("High gear ratio 1 x 2", i_high, "", 2.00)
for case, i in (("low", i_low), ("high", i_high)):
    n_out = N_IN / i
    T_out = T_IN / 1000 * i * ETA
    show(f"{case.capitalize()} gear output speed", n_out, "rpm",
         {"low": 160.5, "high": 1400}[case], fmt="{:,.1f}")
    show(f"{case.capitalize()} gear output torque (eta 0.95)", T_out, "N*m",
         {"low": 282.6, "high": 32.4}[case], fmt="{:,.1f}")
    err_n = (n_out / SLIDE[case]["n"] - 1) * 100
    err_T = (T_out / SLIDE[case]["T"] - 1) * 100
    note(f"vs slide table: speed {err_n:+.1f} %, torque {err_T:+.1f} %")

r_wheel = SLIDE["low"]["T"] / SLIDE["low"]["F_tractive"]          # m
v_top = SLIDE["high"]["n"] * 2 * math.pi * r_wheel / 60 * 3.6      # km/h
show("Wheel radius implied by the slide table", r_wheel * 1000, "mm", 229.5, fmt="{:,.1f}")
show("Top speed at 1407 rpm, direct drive", v_top, "km/h", 121, fmt="{:,.0f}")

sub("Centre distances (all pairs must mesh at 132 mm)")
for name, dr, dn, _ in PAIRS:
    a = GEARS[dr]["m"] * (GEARS[dr]["z"] + GEARS[dn]["z"]) / 2
    show(f"{name} {dr}-{dn}", a, "mm", 132, fmt="{:,.1f}")
tip_r = GEARS["G2"]["m"] * (GEARS["G2"]["z"] + 2) / 2
show("Tip radius of the 71T m3 gears", tip_r, "mm", 109.5, fmt="{:,.1f}")
show("Tip-to-tip height (109.5 + 132 + 109.5)", 2 * tip_r + 132, "mm", 351, fmt="{:,.0f}")
note("plus running clearance -> about 370 mm internal height")

# -----------------------------------------------------------------------------
hdr("2. SHAFT SPEEDS AND TORQUES")
# Shaft speeds (rpm) and torques (N*mm), no efficiency deduction (safe side)
SPEED = {
    "low":  {"input": N_IN, "counter": N_IN / ratio["Low 1"],
             "output": N_IN / i_low},
    "high": {"input": N_IN, "counter": N_IN / ratio["High 1"],
             "output": N_IN / i_high},
}
TORQUE = {
    "low":  {"input": T_IN, "counter": T_IN * ratio["Low 1"],
             "output": T_IN * i_low},
    "high": {"input": T_IN, "counter": T_IN * ratio["High 1"],
             "output": T_IN * i_high},
}
doc_sp = {"low": (2800, 670.4, 160.5), "high": (2800, 2800, 1400)}
doc_tq = {"low": (17.05, 71.2, 297.4), "high": (17.05, 17.05, 34.1)}
for case in ("low", "high"):
    for k, sh in enumerate(("input", "counter", "output")):
        show(f"{case} gear: {sh} speed", SPEED[case][sh], "rpm", doc_sp[case][k], fmt="{:,.1f}")
        show(f"{case} gear: {sh} torque", TORQUE[case][sh] / 1000, "N*m", doc_tq[case][k])

sub("Free-gear speeds and slip on their needle bearings")
free_speed = {
    "low":  {"G4": N_IN / ratio["High 1"],          # G4 driven by G3 (1:1), always
             "G2": N_IN / ratio["Low 1"],           # G2 driven by G1, always
             "G5": SPEED["low"]["counter"] / ratio["High 2"],
             "G7": SPEED["low"]["counter"] / ratio["Low 2"]},
    "high": {"G4": N_IN / ratio["High 1"],
             "G2": N_IN / ratio["Low 1"],
             "G5": SPEED["high"]["counter"] / ratio["High 2"],
             "G7": SPEED["high"]["counter"] / ratio["Low 2"]},
}
locked = {"low": ("G2", "G7"), "high": ("G4", "G5")}
print(f"  {'gear':<6}{'shaft':<9}{'low: gear / shaft / slip (rpm)':>34}{'high: gear / shaft / slip (rpm)':>36}")
max_slip = 0
for gname in ("G4", "G2", "G5", "G7"):
    sh = GEARS[gname]["shaft"]
    row = f"  {gname:<6}{sh:<9}"
    for case in ("low", "high"):
        ng, ns = free_speed[case][gname], SPEED[case][sh]
        slip = abs(ng - ns)
        tag = "locked" if gname in locked[case] else f"{slip:,.0f}"
        if gname not in locked[case]:
            max_slip = max(max_slip, slip)
        row += f"{ng:>12,.1f}{ns:>10,.1f}{tag:>12}"
    print(row)
show("Largest idle slip", max_slip, "rpm", 2130, fmt="{:,.0f}")
note("If both free gears on one shaft were keyed, that shaft would have to turn")
note("at two speeds at once (e.g. countershaft at 2800 and 670 rpm) -> jam.")

# -----------------------------------------------------------------------------
hdr("3. GEAR DESIGN - Lewis bending and Buckingham-type wear (Bhandari)")
print("  Peff = Cs*Pt/Cv, Cv = 6/(6+v); Sb = m*b*sigma_b*Y, Y = 0.484 - 2.87/z;")
print("  Sw = b*Q*dp*K, Q = 2zg/(zg+zp), K = 0.16*(BHN/100)^2")
K_WEAR = 0.16 * (BHN / 100) ** 2
show("Load-stress factor K (450 BHN)", K_WEAR, "MPa", 3.24)

doc_gear = {"Low 1": (669, 7.48, 2.42, 3.41), "Low 2": (2793, 1.79, 1.50, 2.12),
            "High 1": (258, 19.35, 2.58, 6.27), "High 2": (388, 12.90, 2.20, 4.98)}
MESH = {}
for name, dr, dn, case in PAIRS:
    gp, gg = GEARS[dr], GEARS[dn]
    T_drv = TORQUE[case][gp["shaft"]]
    n_drv = SPEED[case][gp["shaft"]]
    Pt = 2 * T_drv / gp["d"]
    Fr = Pt * math.tan(PHI)
    v = math.pi * gp["d"] * n_drv / 60_000
    Cv = 6 / (6 + v)
    Peff = CS * Pt / Cv
    Y = 0.484 - 2.87 / gp["z"]                 # pinion is weaker (same material)
    Sb = gp["m"] * gp["b"] * SIGMA_B * Y
    Q = 2 * gg["z"] / (gg["z"] + gp["z"])
    Sw = gp["b"] * Q * gp["d"] * K_WEAR
    MESH[name] = dict(Ft=Pt, Fr=Fr, F=math.hypot(Pt, Fr), driver=dr, driven=dn,
                      case=case, Peff=Peff, Q=Q, b=gp["b"], dp=gp["d"])
    sub(f"{name}: {dr}-{dn}  {gp['z']}/{gg['z']}, m{gp['m']}, b {gp['b']} mm  ({case} gear)")
    show("Tangential force Pt = 2T/d", Pt, "N", doc_gear[name][0], fmt="{:,.0f}")
    show("Pitch-line velocity v", v, "m/s", doc_gear[name][1])
    show("Velocity factor Cv", Cv, "", fmt="{:,.3f}")
    show("Effective load Peff", Peff, "N", fmt="{:,.0f}")
    show("Lewis form factor Y (pinion)", Y, "", fmt="{:,.4f}")
    show("Beam strength Sb", Sb, "N", fmt="{:,.0f}")
    show("Wear strength Sw", Sw, "N", fmt="{:,.0f}")
    show("Bending FoS = Sb/Peff", Sb / Peff, "", doc_gear[name][2])
    show("Wear FoS = Sw/Peff", Sw / Peff, "", doc_gear[name][3])

sub("Hardness needed by the limiting pair (Low 2) for wear FoS 1.5")
m2 = MESH["Low 2"]
K_req = 1.5 * m2["Peff"] / (m2["b"] * m2["Q"] * m2["dp"])
BHN_req = 100 * math.sqrt(K_req / 0.16)
show("Minimum hardness", BHN_req, "BHN", 380, fmt="{:,.0f}")
K_norm = 0.16 * (200 / 100) ** 2          # normalised C45, about 200 BHN (assumed)
show("Wear FoS if left normalised (~200 BHN)",
     m2["b"] * m2["Q"] * m2["dp"] * K_norm / m2["Peff"], "", 0.42)

# -----------------------------------------------------------------------------
hdr("4. GEAR MESH FORCES  Ft = 2T/d,  Fr = Ft*tan(20 deg)")
doc_force = {"Low 1": (669, 243), "Low 2": (2793, 1016), "High 1": (258, 94), "High 2": (388, 141)}
for name in MESH:
    show(f"{name} Ft", MESH[name]["Ft"], "N", doc_force[name][0], fmt="{:,.0f}")
    show(f"{name} Fr", MESH[name]["Fr"], "N", doc_force[name][1], fmt="{:,.0f}")
    show(f"{name} resultant", MESH[name]["F"], "N", fmt="{:,.0f}")
note("Directions: radial forces push the meshing shafts apart (plane V);")
note("tangential forces act in plane H; on the countershaft the driven gear")
note("and the driving pinion get opposite tangential forces.")


# =============================================================================
# Shaft model
# =============================================================================
class Shaft:
    def __init__(self, name, segments, supports):
        self.name = name
        self.seg = segments
        self.xa, self.xb = supports
        self.x0, self.x1 = segments[0][0], segments[-1][1]

    def d(self, x):
        for a, b, d in self.seg:
            if a <= x < b:
                return d
        return self.seg[-1][2]


def reactions(loads, xa, xb):
    """loads: [(x, F)] in one plane. Returns RA, RB with RA + RB = sum(F)."""
    s = sum(F for _, F in loads)
    rb = sum(F * (x - xa) for x, F in loads) / (xb - xa)
    return s - rb, rb


def moment(x, loads, xa, xb):
    """Bending moment at x from the forces to its left (supports react)."""
    ra, rb = reactions(loads, xa, xb)
    forces = list(loads) + [(xa, -ra), (xb, -rb)]
    return sum(F * (x - xi) for xi, F in forces if xi < x)


def deflection(shaft, loads, h=0.25):
    """Integrate y'' = M/(E I) along the stepped shaft, y = 0 at both bearings."""
    n = int(round((shaft.x1 - shaft.x0) / h))
    xs = [shaft.x0 + i * h for i in range(n + 1)]
    k = [moment(x, loads, shaft.xa, shaft.xb) / (E * math.pi * shaft.d(x) ** 4 / 64) for x in xs]
    th, y = [0.0], [0.0]
    for i in range(1, n + 1):
        th.append(th[-1] + 0.5 * (k[i - 1] + k[i]) * h)
        y.append(y[-1] + 0.5 * (th[i - 1] + th[i]) * h)
    ia = int(round((shaft.xa - shaft.x0) / h))
    ib = int(round((shaft.xb - shaft.x0) / h))
    c2 = -(y[ib] - y[ia]) / (shaft.xb - shaft.xa)
    c1 = -y[ia] - c2 * shaft.xa
    y = [yi + c1 + c2 * x for yi, x in zip(y, xs)]
    th = [ti + c2 for ti in th]

    def at(x):
        i = int(round((x - shaft.x0) / h))
        return y[i], th[i]
    return at


SHAFTS = {k: Shaft(k, PROFILE[k], SUPPORTS[k]) for k in PROFILE}


def shaft_loads(sh, case):
    """Gear loads on a shaft: list of (x, F_V, F_H)."""
    if sh == "input":
        p = MESH["Low 1"] if case == "low" else MESH["High 1"]
        g = GEARS[p["driver"]]
        return [(g["x"], p["Fr"], p["Ft"])]
    if sh == "output":
        p = MESH["Low 2"] if case == "low" else MESH["High 2"]
        g = GEARS[p["driven"]]
        return [(g["x"], p["Fr"], p["Ft"])]
    # countershaft: driven gear +Ft, driving pinion -Ft; both Fr the same way
    p_in, p_out = (MESH["Low 1"], MESH["Low 2"]) if case == "low" else (MESH["High 1"], MESH["High 2"])
    return [(GEARS[p_in["driven"]]["x"], p_in["Fr"], p_in["Ft"]),
            (GEARS[p_out["driver"]]["x"], p_out["Fr"], -p_out["Ft"])]


def planes(sh, case):
    L = shaft_loads(sh, case)
    return [(x, fv) for x, fv, _ in L], [(x, fh) for x, _, fh in L]


def M_at(sh, case, x, shaft=None):
    s = shaft or SHAFTS[sh]
    V, H = planes(sh, case)
    mv, mh = moment(x, V, s.xa, s.xb), moment(x, H, s.xa, s.xb)
    return mv, mh, math.hypot(mv, mh)


def bearing_loads(sh, case, shaft=None):
    s = shaft or SHAFTS[sh]
    V, H = planes(sh, case)
    av, bv = reactions(V, s.xa, s.xb)
    ah, bh = reactions(H, s.xa, s.xb)
    return (abs(av), abs(ah), math.hypot(av, ah)), (abs(bv), abs(bh), math.hypot(bv, bh))


# -----------------------------------------------------------------------------
hdr("5. SHAFT REACTIONS AND BENDING MOMENTS  (simply supported, planes V and H)")
DOC_REACT = {
    ("input", "low"):    ((60, 164, 174), (184, 505, 538), {"G1": (6.1, 16.7, 17.7)}),
    ("input", "high"):   ((73, 201, 214), (21, 57, 61), {"G3": (2.2, 6.0, 6.4)}),
    ("counter", "low"):  ((280, 112, 301), (980, 2236, 2442), {"G2": (28.5, 11.4, 30.7), "G8": (34.3, 78.3, 85.5)}),
    ("counter", "high"): ((138, 85, 162), (97, 215, 236), {"G4": (4.1, 2.6, 4.9), "G6": (11.0, 24.2, 26.6)}),
    ("output", "low"):   ((252, 693, 738), (764, 2100, 2234), {"G7": (26.7, 73.5, 78.2)}),
    ("output", "high"):  ((113, 311, 331), (28, 77, 82), {"G5": (3.2, 8.7, 9.3)}),
}
BNAME = {"input": ("A1", "A2"), "counter": ("B1", "B2"), "output": ("C1", "C2")}
for (sh, case), (dA, dB, dM) in DOC_REACT.items():
    sub(f"{sh} shaft, {case} gear (span {SHAFTS[sh].xb - SHAFTS[sh].xa} mm)")
    rA, rB = bearing_loads(sh, case)
    for lab, r, d in ((BNAME[sh][0], rA, dA), (BNAME[sh][1], rB, dB)):
        for j, comp in enumerate(("V", "H", "resultant")):
            show(f"{lab} {comp}", r[j], "N", d[j], fmt="{:,.0f}")
    for gname, dm in dM.items():
        mv, mh, m = M_at(sh, case, GEARS[gname]["x"])
        show(f"Moment at {gname}: V", abs(mv) / 1000, "N*m", dm[0], fmt="{:,.1f}")
        show(f"Moment at {gname}: H", abs(mh) / 1000, "N*m", dm[1], fmt="{:,.1f}")
        show(f"Moment at {gname}: resultant M", m / 1000, "N*m", dm[2], fmt="{:,.1f}")

# -----------------------------------------------------------------------------
hdr("6. ASME CODE DIAMETERS AND TORSIONAL RIGIDITY")
TAU_ALL = 0.75 * min(0.30 * SYT, 0.18 * SUT)       # keyway reduces it by 25 %
show("Allowable shear stress (with keyway)", TAU_ALL, "MPa", 78.75)


def asme_d(M, T, tau=TAU_ALL):
    return (16 / (math.pi * tau) * math.hypot(KM * M, KT * T)) ** (1 / 3)


cases_asme = [
    ("Input at G1 (low)", M_at("input", "low", 102)[2], TORQUE["low"]["input"], 14.1),
    ("Input coupling end (torque only)", 0.0, TORQUE["low"]["input"], 11.8),
    ("Countershaft at G8 (low)", M_at("counter", "low", 263)[2], TORQUE["low"]["counter"], 23.5),
    ("Output at G7 (low)", M_at("output", "low", 263)[2], TORQUE["low"]["output"], 31.3),
    ("Output coupling end (torque only)", 0.0, TORQUE["low"]["output"], 30.7),
]
for lab, M, T, doc in cases_asme:
    show(lab + " - min d", asme_d(M, T), "mm", doc, fmt="{:,.1f}")

TAU_TWIST = G_MOD * math.pi / (180 * 40)            # 1 deg in 20 d
show("Shear stress for 1 deg twist in 20 d", TAU_TWIST, "MPa", 34.6, fmt="{:,.1f}")
d_twist = (16 * TORQUE["low"]["output"] / (math.pi * TAU_TWIST)) ** (1 / 3)
show("Output: min d for torsional rigidity", d_twist, "mm", 35.2, fmt="{:,.1f}")
note("-> coupling end d38, bearing seats d40, gear zone d45 (doc)")

# -----------------------------------------------------------------------------
hdr("7. FATIGUE (DE-Goodman) AND YIELD AT THE CRITICAL SECTIONS")
print("  1/n = 16/(pi d^3) [2 Kf Ma/Se + sqrt(3) Kfs Tm/Sut],  n_y = Syt/sqrt(sa^2 + 3 tm^2)")
print("  Se = ka kb kc kd ke (0.5 Sut), ka = 4.51 Sut^-0.265, kb = 1.24 d^-0.107, ke = 0.897")


def neuber_sqrt_a(torsion=False):
    S = SUT / 6.894757 + (20 if torsion else 0)      # kpsi (Shigley eq. 6-35)
    return 0.246 - 3.08e-3 * S + 1.51e-5 * S ** 2 - 2.67e-8 * S ** 3   # sqrt(in)


def kf_from_kt(Kt, r_mm, torsion=False):
    q = 1 / (1 + neuber_sqrt_a(torsion) / math.sqrt(r_mm / 25.4))
    return 1 + q * (Kt - 1)


def notch(kind, d):
    if kind == "key":       # keyseat, r/d = 0.02: Kt 2.14, Kts 3.0
        r = 0.02 * d
        return kf_from_kt(2.14, r), kf_from_kt(3.0, r, True)
    r = 1.0                 # bearing shoulder, r = 1 mm: Kt 2.0, Kts 1.6
    return kf_from_kt(2.0, r), kf_from_kt(1.6, r, True)


KA_SURF = 4.51 * SUT ** -0.265
show("Surface factor ka (machined)", KA_SURF, "", 0.828, fmt="{:,.3f}")


def Se(d):
    return KA_SURF * 1.24 * d ** -0.107 * 1.0 * 1.0 * 0.897 * 0.5 * SUT


def fatigue(d, M, T, kind):
    Kf, Kfs = notch(kind, d)
    se = Se(d)
    inv_n = 16 / (math.pi * d ** 3) * (2 * Kf * M / se + math.sqrt(3) * Kfs * T / SUT)
    sa = Kf * 32 * M / (math.pi * d ** 3)
    tm = Kfs * 16 * T / (math.pi * d ** 3)
    ny = SYT / math.sqrt(sa ** 2 + 3 * tm ** 2)
    return dict(Kf=Kf, Kfs=Kfs, Se=se, sa=sa, tm=tm, nf=1 / inv_n, ny=ny)


SHOULDER = 9.5   # mm from bearing centre to the rear shoulders (as in the doc)
SECTIONS = [  # label, shaft, case, x (None = coupling, M = 0), d, notch, T, doc (Se, nf, ny)
    ("Input G1 pinion (low)", "input", "low", 102, 30, "key", TORQUE["low"]["input"], (192.0, 11.8, 19.3)),
    ("Input G3 seat (high)", "input", "high", 30, 30, "key", TORQUE["high"]["input"], (192.0, 22.1, 24.3)),
    ("Input coupling keyway", "input", "low", None, 20, "key", TORQUE["low"]["input"], (200.5, 13.4, 7.8)),
    ("Counter G8 pinion (low)", "counter", "low", 263, 38, "key", TORQUE["low"]["counter"], (187.2, 5.0, 8.7)),
    ("Counter sleeve 1 spline (low)", "counter", "low", X_HUB1, 38, "key", TORQUE["low"]["counter"], (187.2, 11.9, 11.9)),
    ("Counter G6 seat (high)", "counter", "high", 185, 38, "key", TORQUE["high"]["counter"], (187.2, 17.0, 31.2)),
    ("Counter B2 shoulder (low)", "counter", "low", 298 - SHOULDER, 30, "shoulder", 0.0, (192.0, 12.7, 23.2)),
    ("Output G7 seat (low)", "output", "low", 263, 45, "key", TORQUE["low"]["output"], (183.8, 4.8, 4.7)),
    ("Output sleeve 2 spline (low)", "output", "low", X_HUB2, 45, "key", TORQUE["low"]["output"], (183.8, 5.8, 4.8)),
    ("Output C2 shoulder (low)", "output", "low", 298 - SHOULDER, 40, "shoulder", TORQUE["low"]["output"], (186.2, 7.6, 5.8)),
    ("Output coupling keyway", "output", "low", None, 38, "key", TORQUE["low"]["output"], (187.2, 5.0, 2.9)),
]
print(f"\n  {'section':<32}{'d':>4}{'M N*m':>8}{'T N*m':>8}{'Kf/Kfs':>12}{'Se':>8}{'sa/tm MPa':>13}")
FAT = {}
for lab, sh, case, x, d, kind, T, doc in SECTIONS:
    M = 0.0 if x is None else M_at(sh, case, x)[2]
    r = fatigue(d, M, T, kind)
    FAT[lab] = r
    print(f"  {lab:<32}{d:>4}{M/1000:>8.1f}{T/1000:>8.2f}{r['Kf']:>7.2f}/{r['Kfs']:<4.2f}"
          f"{r['Se']:>8.1f}{r['sa']:>7.1f}/{r['tm']:<5.1f}")
for lab, sh, case, x, d, kind, T, doc in SECTIONS:
    r = FAT[lab]
    show(f"{lab}: Se", r["Se"], "MPa", doc[0], fmt="{:,.1f}")
    show(f"{lab}: n fatigue", r["nf"], "", doc[1], fmt="{:,.1f}")
    show(f"{lab}: n yield", r["ny"], "", doc[2], fmt="{:,.1f}")
nf_min = min(FAT.values(), key=lambda r: r["nf"])
show("Lowest fatigue FoS", nf_min["nf"], "", 4.8, fmt="{:,.1f}")
show("Lowest yield FoS", min(r["ny"] for r in FAT.values()), "", 2.9, fmt="{:,.1f}")

# -----------------------------------------------------------------------------
hdr("8. DEFLECTION AND SLOPE  (EI y'' = M integrated along the stepped shaft)")
note("gear values are for the gears carrying load in that gear, as in the doc;")
note("idle gears (meshing with a free gear, no tooth load) are listed separately")
print(f"  limits: gear deflection {LIM_GEAR_DEFL} mm, gear slope {LIM_GEAR_SLOPE} rad, bearing slope {LIM_BRG_SLOPE} rad")
DOC_DEFL = {"input": (0.002, 0.00005, 0.00009), "counter": (0.014, 0.00024, 0.00031),
            "output": (0.002, 0.00004, 0.00008)}
gears_on = {sh: [g for g, v in GEARS.items() if v["shaft"] == sh] for sh in PROFILE}
LOADED = {("input", "low"): ["G1"], ("input", "high"): ["G3"],
          ("counter", "low"): ["G2", "G8"], ("counter", "high"): ["G4", "G6"],
          ("output", "low"): ["G7"], ("output", "high"): ["G5"]}


def defl_report(sh, shaft=None):
    s = shaft or SHAFTS[sh]
    worst = {"y": (0, ""), "gs": (0, ""), "bs": (0, ""), "idle": (0, "")}
    for case in ("low", "high"):
        V, H = planes(sh, case)
        fv, fh = deflection(s, V), deflection(s, H)
        for g in gears_on[sh]:
            x = GEARS[g]["x"]
            (yv, tv), (yh, th) = fv(x), fh(x)
            y, t = math.hypot(yv, yh), math.hypot(tv, th)
            if g not in LOADED[(sh, case)]:          # idle mesh, no load on the teeth
                if y > worst["idle"][0]:
                    worst["idle"] = (y, f"{g}, {case}")
                continue
            if y > worst["y"][0]:
                worst["y"] = (y, f"{g}, {case}")
            if t > worst["gs"][0]:
                worst["gs"] = (t, f"{g}, {case}")
        for bx, bn in zip((s.xa, s.xb), BNAME[sh]):
            (yv, tv), (yh, th) = fv(bx), fh(bx)
            t = math.hypot(tv, th)
            if t > worst["bs"][0]:
                worst["bs"] = (t, f"{bn}, {case}")
    return worst


for sh in ("input", "counter", "output"):
    sub(f"{sh} shaft")
    w = defl_report(sh)
    d = DOC_DEFL[sh]
    show(f"Max gear deflection ({w['y'][1]})", w["y"][0], "mm", d[0], fmt="{:,.3f}")
    show(f"Max gear slope ({w['gs'][1]})", w["gs"][0], "rad", d[1], fmt="{:,.5f}")
    show(f"Max bearing slope ({w['bs'][1]})", w["bs"][0], "rad", d[2], fmt="{:,.5f}")
    show(f"Largest deflection at an idle gear ({w['idle'][1]})", w["idle"][0], "mm", fmt="{:,.3f}")
    ok = w["y"][0] <= LIM_GEAR_DEFL and w["gs"][0] <= LIM_GEAR_SLOPE and w["bs"][0] <= LIM_BRG_SLOPE
    note("all within limits" if ok else "LIMIT EXCEEDED")

# -----------------------------------------------------------------------------
hdr("9. TORSIONAL TWIST (low gear)  theta = sum T L_i/(G J_i)")
TWIST_SPAN = {"input": (-60, 102), "counter": (X_HUB1, 263), "output": (X_HUB2, 400)}
DOC_TWIST = {"input": (0.06, 10.9), "counter": (0.05, 6.6), "output": (0.15, 27.6)}
for sh, (xa, xb) in TWIST_SPAN.items():
    T = TORQUE["low"][sh]
    theta, dmin = 0.0, 1e9
    for a, b, d in PROFILE[sh]:
        L = max(0.0, min(b, xb) - max(a, xa))
        if L > 0:
            theta += T * L / (G_MOD * math.pi * d ** 4 / 32)
            dmin = min(dmin, d)
    tau = 16 * T / (math.pi * dmin ** 3)
    show(f"{sh}: twist over loaded length x {xa}..{xb}", math.degrees(theta), "deg", DOC_TWIST[sh][0])
    show(f"{sh}: max shear stress from torque (d{dmin})", tau, "MPa", DOC_TWIST[sh][1], fmt="{:,.1f}")
note(f"limit {TAU_TWIST:.1f} MPa (1 deg per 20 d)")

# -----------------------------------------------------------------------------
hdr("10. FIRST CRITICAL SPEED (Rayleigh)  w = sqrt(g sum m y / sum m y^2)")
note("solid-disc gear masses (pitch diameter x face width) plus shaft mass")
m_G7 = RHO * math.pi / 4 * GEARS["G7"]["d"] ** 2 * GEARS["G7"]["b"]
show("Mass of 71T m3 gear, b 36 (solid disc)", m_G7, "kg", 10.1, fmt="{:,.1f}")
N_MAX = {"input": 2800, "counter": 2800, "output": 1400}
DOC_NC = {"input": 96_000, "counter": 21_000, "output": 88_000}


def critical_speed(sh, shaft=None, dx=5.0):
    s = shaft or SHAFTS[sh]
    masses = [(GEARS[g]["x"], RHO * math.pi / 4 * GEARS[g]["d"] ** 2 * GEARS[g]["b"]) for g in gears_on[sh]]
    x = s.x0
    while x < s.x1 - 1e-9:
        xm = x + dx / 2
        masses.append((xm, RHO * math.pi / 4 * s.d(xm) ** 2 * dx))
        x += dx
    # weight m*g: kg * mm/s^2 / 1000 = N
    f = deflection(s, [(xm, m * GRAV / 1000) for xm, m in masses], h=0.5)
    num = sum(m * f(xm)[0] for xm, m in masses)
    den = sum(m * f(xm)[0] ** 2 for xm, m in masses)
    w = math.sqrt(GRAV * num / den)
    return w * 60 / (2 * math.pi)


for sh in ("input", "counter", "output"):
    nc = critical_speed(sh)
    show(f"{sh}: first critical speed", nc, "rpm", DOC_NC[sh], fmt="{:,.0f}", rel=0.10)
    note(f"ratio to max running speed {nc / N_MAX[sh]:.1f} x {N_MAX[sh]} rpm (needs >= 2)")
note("(doc values are rounded 'about' figures, so a 10 % band is used here)")

# -----------------------------------------------------------------------------
hdr("11. ROLLING BEARINGS  L10 = (C/P)^3 x 1e6 rev, L10h = L10/(60 n), P = ka Fr")


def L10h(C, Fr, n):
    P = KA * Fr
    return (C / P) ** 3 * 1e6 / (60 * n)


def C_req(Fr, n, hours=L10H_TARGET):
    return KA * Fr * (60 * n * hours / 1e6) ** (1 / 3)


DOC_BRG = {"A1": (174, 2_120_000, 214, 1_140_000, 30.4), "A2": (538, 71_800, 61, 49_000_000, 12.1),
           "B1": (301, 4_410_000, 162, 6_740_000, 31.0), "B2": (2442, 25_600, 236, 6_840_000, 5.5),
           "C1": (738, 5_140_000, 331, 6_550_000, 21.5), "C2": (2234, 184_900, 82, 430_000_000, 7.1)}
BRG_LOAD = {}
for bn, sh, x, typ in BEARINGS:
    c = BRG[typ]
    sub(f"{bn}  {sh} shaft at x = {x}, SKF {typ}  ({c['d']}x{c['D']}x{c['B']}, C {c['C']/1000} kN, C0 {c['C0']/1000} kN)")
    s0_min = 1e9
    for j, case in enumerate(("low", "high")):
        rA, rB = bearing_loads(sh, case)
        Fr = (rA if bn == BNAME[sh][0] else rB)[2]
        BRG_LOAD[(bn, case)] = Fr
        n = SPEED[case][sh]
        show(f"{case}: Fr", Fr, "N", DOC_BRG[bn][2 * j], fmt="{:,.0f}")
        show(f"{case}: L10h at {n:,.1f} rpm", L10h(c["C"], Fr, n), "h", DOC_BRG[bn][2 * j + 1], fmt="{:,.0f}", rel=0.02)
        s0_min = min(s0_min, c["C0"] / (KA * Fr))
    show("min static safety s0 = C0/(ka Fr)", s0_min, "", DOC_BRG[bn][4], fmt="{:,.1f}")

sub("Worked example: B2 (governing bearing), low gear")
Fr_B2 = BRG_LOAD[("B2", "low")]
show("Equivalent load P = 1.2 x Fr", KA * Fr_B2, "N", 2930, fmt="{:,.0f}")
show("Required C for 10 000 h at 670.4 rpm", C_req(Fr_B2, SPEED["low"]["counter"]) / 1000, "kN", 21.6, fmt="{:,.1f}")
note(f"6306 has {BRG['6306']['C']/1000} kN -> ok;  6206 has {BRG['6206']['C']/1000} kN -> falls short")

sub("Rear-bearing position study: B2 and C2 at x = 310 vs 298")
alt_counter = Shaft("counter@310", [(-10, 10, 30), (10, 300, 38), (300, 320, 30)], (0, 310))
alt_output = Shaft("output@310", [(147, 167, 40), (167, 300, 45), (300, 320, 40), (320, 412, 38)], (157, 310))
for lab, s_c, s_o, doc in (("at 310", alt_counter, alt_output, (110.3, 0.31, 96.8, 2347, 28_900)),
                           ("at 298 (selected)", SHAFTS["counter"], SHAFTS["output"], (85.5, 0.24, 78.2, 2442, 25_600))):
    m_g8 = M_at("counter", "low", 263, s_c)[2] / 1000
    V, H = planes("counter", "low")
    (yv, tv), (yh, th) = deflection(s_c, V)(263), deflection(s_c, H)(263)
    slope = math.hypot(tv, th) * 1000
    m_g7 = M_at("output", "low", 263, s_o)[2] / 1000
    fb2 = bearing_loads("counter", "low", s_c)[1][2]
    show(f"Rear bearings {lab}: countershaft M at G8", m_g8, "N*m", doc[0], fmt="{:,.1f}")
    show(f"Rear bearings {lab}: countershaft slope at G8", slope, "mrad", doc[1])
    show(f"Rear bearings {lab}: output M at G7", m_g7, "N*m", doc[2], fmt="{:,.1f}")
    show(f"Rear bearings {lab}: B2 load", fb2, "N", doc[3], fmt="{:,.0f}")
    show(f"Rear bearings {lab}: B2 (6306) life", L10h(BRG["6306"]["C"], fb2, SPEED["low"]["counter"]), "h",
         doc[4], fmt="{:,.0f}", rel=0.02)

# -----------------------------------------------------------------------------
hdr("12. NEEDLE BEARINGS UNDER THE FREE GEARS  (static: C0 >= 2 F at engaged mesh load)")
DOC_NEEDLE = {"G7": 2972, "G2": 711, "G5": 413, "G4": 275}
for gname, mesh in (("G7", "Low 2"), ("G2", "Low 1"), ("G5", "High 2"), ("G4", "High 1")):
    F = MESH[mesh]["F"]
    show(f"{gname}: engaged mesh load", F, "N", DOC_NEEDLE[gname], fmt="{:,.0f}")
    show(f"{gname}: required needle-bearing C0", 2 * F / 1000, "kN", fmt="{:,.2f}")
note(f"idle slip speeds are 175 to {max_slip:,.0f} rpm (section 2), well within needle-cage limits")

# -----------------------------------------------------------------------------
hdr("13. KEYS - doc table  (IS 2048 / DIN 6885, C45, Td = 1.5 T)")
TAU_KEY = 0.5 * SYT / 2.5
SIG_KEY = SYT / 2.5
show("Key allowable shear stress", TAU_KEY, "MPa", 70, fmt="{:,.0f}")
show("Key allowable crushing stress", SIG_KEY, "MPa", 140, fmt="{:,.0f}")


def key_lengths(d, b, h, T):
    Td = 1.5 * T
    return 2 * Td / (d * b * TAU_KEY), 4 * Td / (d * h * SIG_KEY)


DOC_KEYS = [("Input coupling", 20, 6, 6, TORQUE["low"]["input"], (6.1, 6.1), 20),
            ("Input G3 (66T)", 30, 8, 7, TORQUE["high"]["input"], (3.0, 3.5), 16),
            ("Countershaft G6 (44T)", 38, 10, 8, TORQUE["high"]["counter"], (1.9, 2.4), 16),
            ("Output coupling", 38, 10, 8, TORQUE["low"]["output"], (33.5, 41.9), 45)]
for lab, d, b, h, T, doc, L in DOC_KEYS:
    ls, lc = key_lengths(d, b, h, T)
    show(f"{lab} d{d}, {b}x{h}: l shear", ls, "mm", doc[0], fmt="{:,.1f}")
    show(f"{lab} d{d}, {b}x{h}: l crush", lc, "mm", doc[1], fmt="{:,.1f}")
    note(f"doc key length {L} mm")


# =============================================================================
# PART B - FOLLOW-UP CHECKS (after the doc)
# =============================================================================
hdr("14. GEAR KEYS G3 AND G6 - full design to standard lengths (follow-up)")
KEY_STD = {  # (b, h): t1 shaft depth, t2 hub depth, shortest and longest standard length
    (6, 6): (3.5, 2.8, 14, 70),
    (8, 7): (4.0, 3.3, 18, 90),
    (10, 8): (5.0, 3.3, 22, 110),
}
STD_L = [6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63, 70, 80, 90, 100, 110, 125, 140]
note("Form A keys (round ends, end-milled keyseat): only l - b carries load.")


def design_key(lab, d, b, h, T, hub):
    t1, t2, lmin, lmax = KEY_STD[(b, h)]
    ls, lc = key_lengths(d, b, h, T)
    l_need = max(ls, lc) + b                         # Form A
    l = next(L for L in STD_L if L >= max(l_need, lmin))
    leff = l - b
    Td = 1.5 * T
    tau = 2 * Td / (d * b * leff)
    sig = 4 * Td / (d * h * leff)
    sub(f"{lab}: shaft d{d}, key {b} x {h}, T = {T/1000:.2f} N*m, Td = {Td/1000:.2f} N*m")
    show("strength length + b (Form A)", l_need, "mm", fmt="{:,.1f}")
    show("shortest standard length for this section", lmin, "mm", fmt="{:,.0f}")
    show("chosen key length", l, "mm", fmt="{:,.0f}")
    show("shear stress on l - b", tau, "MPa", fmt="{:,.1f}")
    show("crushing stress on l - b", sig, "MPa", fmt="{:,.1f}")
    note(f"{'ok' if tau <= TAU_KEY and sig <= SIG_KEY else 'FAILS'} (limits {TAU_KEY:.0f} / {SIG_KEY:.0f} MPa)")
    note(f"keyseat depth t1 = {t1}, hub depth t2 = {t2} -> shaft dimension d - t1 = {d - t1:.1f}, "
         f"hub dimension d + t2 = {d + t2:.1f} mm")
    note(f"hub length {hub} mm -> {'fits' if l <= hub else f'too short, make the hub at least {l + 3} mm'}")
    e = 1 - 0.2 * b / d - 1.1 * t1 / d
    show("Moore factor e = 1 - 0.2 b/d - 1.1 t1/d", e, "", fmt="{:,.3f}")
    return l, t2


l_G3, t2_G3 = design_key("G3 (66T, input)", 30, 8, 7, TORQUE["high"]["input"], hub=20)
l_G6, t2_G6 = design_key("G6 (44T, countershaft)", 38, 10, 8, TORQUE["high"]["counter"], hub=20)
show("G3 key length", l_G3, "mm", 18, fmt="{:,.0f}", src="chat")
show("G6 key length", l_G6, "mm", 22, fmt="{:,.0f}", src="chat")

sub("Rim left under the hub keyway  (needs >= 1.2 x whole depth 2.25 m)")
for gname, d_bore, t2 in (("G3", 30, t2_G3), ("G6", 38, t2_G6), ("G1", 30, 3.3), ("G8", 38, 3.3)):
    g = GEARS[gname]
    r_root = g["m"] * (g["z"] - 2.5) / 2
    rim = r_root - (d_bore / 2 + t2)
    need = 1.2 * 2.25 * g["m"]
    show(f"{gname} ({g['z']}T m{g['m']}) on d{d_bore}: rim under keyway", rim, "mm", fmt="{:,.2f}")
    note(f"need {need:.1f} mm -> {'ok' if rim >= need else 'cannot be keyed (cut integral)'}")
show("G3 rim", GEARS["G3"]["m"] * (GEARS["G3"]["z"] - 2.5) / 2 - (15 + 3.3), "mm", 45.2, fmt="{:,.1f}", src="chat")
show("G6 rim", GEARS["G6"]["m"] * (GEARS["G6"]["z"] - 2.5) / 2 - (19 + 3.3), "mm", 19.2, fmt="{:,.1f}", src="chat")

sub("Output coupling key with Form A ends")
ls, lc = key_lengths(38, 10, 8, TORQUE["low"]["output"])
show("effective length of the doc's 45 mm Form A key", 45 - 10, "mm", fmt="{:,.0f}")
show("crushing length needed", lc, "mm", 41.9, fmt="{:,.1f}")
l_cpl = next(L for L in STD_L if L >= lc + 10)
show("Form A key length needed", l_cpl, "mm", 56, fmt="{:,.0f}", src="chat")
note("-> use a 56 mm Form A key (coupling hub >= 56 mm), or keep 45 mm with a Form B key")

# -----------------------------------------------------------------------------
hdr("15. DOG-CLUTCH SLEEVES - preliminary sizing (follow-up; geometry assumed)")
T_S1 = TORQUE["low"]["counter"]      # sleeve 1 carries the countershaft torque in low
T_S2 = TORQUE["low"]["output"]       # sleeve 2 carries the full output torque in low
show("Sleeve 1 torque (low gear)", T_S1 / 1000, "N*m", 71.2, fmt="{:,.1f}")
show("Sleeve 1 design torque (x 1.5)", 1.5 * T_S1 / 1000, "N*m", 107, fmt="{:,.0f}", src="chat")
show("Sleeve 2 torque (low gear)", T_S2 / 1000, "N*m", 297.4, fmt="{:,.1f}")
show("Sleeve 2 design torque (x 1.5)", 1.5 * T_S2 / 1000, "N*m", 446, fmt="{:,.0f}", src="chat")
DOG = dict(n=6, n_share=4, r_m=32.0, h_eng=6.0, t_rad=10.0, t_circ=14.0, h_dog=8.0)
note(f"assumed: {DOG['n']} dogs at r_m {DOG['r_m']} mm, {DOG['n_share']} sharing load, engagement {DOG['h_eng']} mm,")
note(f"radial depth {DOG['t_rad']} mm, circumferential thickness {DOG['t_circ']} mm, dog height {DOG['h_dog']} mm")
for lab, T in (("Sleeve 2", T_S2), ("Sleeve 1", T_S1)):
    F = 1.5 * T / (DOG["r_m"] * DOG["n_share"])
    sig_c = F / (DOG["h_eng"] * DOG["t_rad"])
    tau = F / (DOG["t_circ"] * DOG["t_rad"])
    sig_b = F * DOG["h_dog"] / (DOG["t_rad"] * DOG["t_circ"] ** 2 / 6)
    sub(lab)
    show("force per dog", F / 1000, "kN", {"Sleeve 2": 3.5, "Sleeve 1": None}[lab], fmt="{:,.2f}", rel=0.03, src="chat")
    show("crushing on the dog face", sig_c, "MPa", {"Sleeve 2": 58, "Sleeve 1": None}[lab], fmt="{:,.0f}", rel=0.03, src="chat")
    show("root shear", tau, "MPa", fmt="{:,.1f}")
    show("root bending (load at dog tip)", sig_b, "MPa", fmt="{:,.1f}")
    note("ok even against C45 key allowables (140 / 70 MPa); use case-hardened 20MnCr5 for impact")
show("Clearance per side (50 mm gap, 30 mm sleeve)", (50 - 30) / 2, "mm", 10, fmt="{:,.0f}")
note("10 mm per side with +/- 8 mm rail travel gives 6-8 mm of dog engagement")

# -----------------------------------------------------------------------------
hdr("16. BEARING CHANGE STUDY - using the input's 6205 on the other shafts (follow-up)")
n_c = SPEED["low"]["counter"]
n_o = SPEED["low"]["output"]
sub("Life with a 6205 at each position (low gear governs)")
for bn, sh, x, _ in BEARINGS[2:]:
    for case in ("low", "high"):
        Fr = BRG_LOAD[(bn, case)]
        n = SPEED[case][sh]
        life = L10h(BRG["6205"]["C"], Fr, n)
        print(f"  {bn} {case:<5} Fr {Fr:>6,.0f} N at {n:>7,.1f} rpm -> L10h {life:>13,.0f} h "
              f"{'ok' if life >= L10H_TARGET else 'BELOW 10 000 h'}")
L_B2_6205 = L10h(BRG["6205"]["C"], BRG_LOAD[("B2", "low")], n_c)
show("B2 with a single 6205, continuous low gear", L_B2_6205, "h", 3200, fmt="{:,.0f}", rel=0.02, src="chat")
show("C2 with a 6205 (bearing itself)", L10h(BRG["6205"]["C"], BRG_LOAD[("C2", "low")], n_o), "h",
     17_500, fmt="{:,.0f}", rel=0.02, src="chat")

sub("B2 options")
L_B2_hi = L10h(BRG["6205"]["C"], BRG_LOAD[("B2", "high")], SPEED["high"]["counter"])
f_max = (1 / L10H_TARGET - 1 / L_B2_hi) / (1 / L_B2_6205 - 1 / L_B2_hi)
show("single 6205: max share of time in low gear", f_max * 100, "%", 30, fmt="{:,.0f}", rel=0.08, src="chat")
note("(Miner's rule: 1/L = f/L_low + (1-f)/L_high >= 1/10 000 h)")
C_pair = 2 ** 0.7 * BRG["6205"]["C"]
show("matched pair of 6205: C = 2^0.7 x 14.8 kN", C_pair / 1000, "kN", 24.0, fmt="{:,.1f}", src="chat")
show("matched pair of 6205: life, continuous low", L10h(C_pair, BRG_LOAD[("B2", "low")], n_c), "h",
     13_700, fmt="{:,.0f}", rel=0.02, src="chat")
show("6305 (25 x 62 x 17): life, continuous low", L10h(BRG["6305"]["C"], BRG_LOAD[("B2", "low")], n_c), "h",
     12_700, fmt="{:,.0f}", rel=0.02, src="chat")

sub("New d25 seats (B1, B2, C1): bending at the shoulders, 7.5 mm from the bearing centre")
for bn, sh, xb in (("B1", "counter", 0), ("B2", "counter", 298), ("C1", "output", 157)):
    xs = xb + 7.5 if xb == SHAFTS[sh].xa else xb - 7.5
    M = max(M_at(sh, c, xs)[2] for c in ("low", "high"))
    r = fatigue(25, M, 0.0, "shoulder")        # no torque passes these seats
    show(f"{bn} d25 shoulder: M", M / 1000, "N*m", fmt="{:,.1f}")
    show(f"{bn} d25 shoulder: n fatigue", r["nf"], "", fmt="{:,.1f}")
note("no torque passes B1, B2 or C1, so d25 seats are strong enough")

sub("Why C2 cannot take a 6205: the full output torque passes through its seat")
T_o = TORQUE["low"]["output"]
tau25 = 16 * T_o / (math.pi * 25 ** 3)
d_asme_c2 = (16 / (math.pi * min(0.30 * SYT, 0.18 * SUT)) * KT * T_o) ** (1 / 3)
show("shear stress at a d25 seat", tau25, "MPa", 97, fmt="{:,.0f}", rel=0.02, src="chat")
show("ASME min d at the seat (no keyway, torque only)", d_asme_c2, "mm", 27.9, fmt="{:,.1f}", src="chat")
show("torsional-rigidity min d", d_twist, "mm", 35.2, fmt="{:,.1f}")
note("assembly: C2 slides on over the d38 coupling end, a 25 mm bore cannot pass it")
tau35 = 16 * T_o / (math.pi * 35 ** 3)
twist35 = math.degrees(T_o * 20 / (G_MOD * math.pi * 35 ** 4 / 32))
show("6207 at C2: shear stress at d35", tau35, "MPa", 35.3, fmt="{:,.1f}", src="chat")
show("6207 at C2: extra twist over the 20 mm seat", twist35, "deg", 0.03, fmt="{:,.2f}", src="chat")
show("6207 at C2: life, continuous low", L10h(BRG["6207"]["C"], BRG_LOAD[("C2", "low")], n_o), "h",
     106_000, fmt="{:,.0f}", rel=0.02, src="chat")
note("Result: 6205 at A1, A2, B1, B2 (with duty-cycle case or matched pair) and C1; 6207 (or 6208) at C2.")
note("Check C and C0 values against your supplier's catalogue.")

# =============================================================================
hdr("SUMMARY - comparison with the doc and with the follow-up (chat) values")
print(f"  values that match: {RESULTS['ok']}")
if RESULTS["diff"]:
    print(f"  values that differ: {len(RESULTS['diff'])}")
    for lab, v, d in RESULTS["diff"]:
        print(f"    {lab}: computed {v:,.4g}, doc {d:,.4g}")
else:
    print("  every compared value matches")
