"""
Folded-cascode OTA bias calculator

Hand calculations with the Level 1 model, including channel-length modulation
and body effect. You choose the currents, overdrives, lengths and margins in
the "Your choices" block. The script works out the widths, bias voltages and
headroom, and checks them against the pass transistors from pass_transistor.py.

Assumed circuit (NMOS input pair folded into PMOS current sources):

  M0        NMOS tail source, gate VBN, carries I_T
  M1, M2    NMOS input pair, gates at 1.65 V, drains on the two fold nodes
  M3, M4    top PMOS current sources, gate VB2, each carries I_B
  M5, M6    PMOS cascodes, gate VCP, each carries I_B - I_T/2
  M7, M8    NMOS cascodes, gate VCN
  M9, M10   NMOS mirror, both gates tied to the drain of M7 (node A)
            The OTA output is the drain of M6 and M8.

  Bias network, all derived from the one 10 uA reference:
  MB0       NMOS diode that takes the 10 uA reference         -> VBN
  MB1, MB2  NMOS sink (copy of M0) pulling I_VB2 through a
            PMOS diode (copy of M3)                           -> VB2
  MB3, MB4  NMOS sink (copy of M0) pulling I_VCP through a
            PMOS diode sized for the cascode gate voltage     -> VCP
  MB5, MB6  PMOS source (copy of M3) pushing I_VCN into an
            NMOS diode sized for the cascode gate voltage     -> VCN

  Capacitors inside the OTA (values are .param in the testbench):
  Cbn, Cbp  VCN and VCP to ground, so the cascode gates hold still during a
            load step and VCP does not follow supply ripple
  Cf1       fold node f1 to ground, balances f1 against f2 (which carries Ccp)

"Copy" means same Vov and, unless L_BIAS says otherwise, the same L. Every W is
calculated at that device's own L and Vds, so the mirror ratios already account
for channel-length modulation.

If your schematic is different, edit devices() and CONNECTIONS to match it.

Run with --netlist to also print the OTA as an HSPICE subcircuit that can be
pasted over the placeholder OTA in the project testbench.
"""

import math
import sys

# EE114 device parameters (from ee114_hspice.sp)
VT0 = 0.5                       # V, threshold magnitude at Vsb = 0
KP = {"n": 50e-6, "p": 25e-6}   # A/V^2
GAMMA = 0.6                     # V^0.5
PHI = 0.8                       # V
LAMBDA_L = 0.1e-6               # m/V, lambda = LAMBDA_L / L
W_MIN = 2e-6
ALLOWED_L_UM = [1, 1.2, 1.4, 1.6, 1.8, 2, 2.2, 2.4, 2.6, 2.8, 3,
                4, 5, 6, 7, 8, 9, 10, 13.8, 20, 50]

# Project conditions (from the handout)
VDD = 5.0
VOUT = 3.3
VCM = 1.65                      # VREF and VFB
I_REF = 10e-6
I_DIV = VOUT / 200e3            # current in R1 + R2, supplied by the pass transistor
VOV_MIN = 0.2
IQ_MAX = 500e-6
IL_SPEC = [10e-3, 1e-3]         # loads where the requirements apply

# Pass transistor candidates (the three picks from pass_transistor.py)
PASS_L = 1e-6
PASS_W = {"10th": 1247e-6, "50th": 502e-6, "90th": 269e-6}

# ----------------------------------------------------------------------------
# Your choices. Starting point -- tune these.
# Currents in A, voltages in V, lengths in m (for example 40e-6, 0.25, 2e-6).
# ----------------------------------------------------------------------------
#I_T = 20e-6                     # tail current (M0)
#I_B = 20e-6                     # current in each top PMOS source (M3, M4); I_B >= I_T

# changing to below: after none of the pass devices worked with any C_C values
#I_T = 60e-6
#I_B = 60e-6

# changing to below: with cascode compensation (Ccn, Ccp) the current can come down.
# 25 uA keeps about 50 mV of overshoot margin in ngspice; 20 uA passes with about 10 mV.
#I_T = 25e-6
#I_B = 25e-6

# changing to below: with the cascode gates bypassed to ground (Cbn, Cbp) the top
# sources can drop to 22 uA. The supply current goes as 2 * I_B, not as I_T.
I_T = 25e-6
I_B = 22e-6


# One row per matched group. Give "vov", or "gm_id" (Vov = 2 / gm_id) instead.
# Values before the FoM search (98 dB design), for reference:
#   tail 0.25 V / 2 um, input 0.21 V / 2 um, top_p 0.25 V / 2 um,
#   casc_p 0.21 V / 2 um, casc_n 0.22 V / 2 um, mirror 0.25 V / 4 um
ROWS = {
    "tail":   {"vov": 0.21, "L": 1e-6},   # M0 (and MB0, MB1, MB3)
    "input":  {"vov": 0.21, "L": 3e-6},   # M1, M2; longer L gives more gain (load regulation)
    "top_p":  {"vov": 0.30, "L": 3e-6},   # M3, M4 (and MB2, MB5); higher Vov gives better PSRR
    "casc_p": {"vov": 0.21, "L": 2.4e-6}, # M5, M6
    "casc_n": {"vov": 0.23, "L": 3e-6},   # M7, M8
    "mirror": {"vov": 0.25, "L": 3e-6},   # M9, M10
}

MARGIN_P = 0.30                 # Vsd of M3, M4 above their Vov (was 0.10)
MARGIN_N = 0.10                 # Vds of M9, M10 above their Vov

I_VB2 = 1.5e-6                  # current in the VB2 branch (MB1, MB2); was 2 uA
I_VCP = 0.5e-6                  # current in the VCP branch (MB3, MB4); was 2 uA
I_VCN = 0.5e-6                  # current in the VCN branch (MB5, MB6); was 2 uA
# At 0.5 uA the diodes need the longest L in the model so that W stays above 2 um.
L_VCP_DIODE = 50e-6             # length of the PMOS diode MB4 (was 6 um)
L_VCN_DIODE = 50e-6             # length of the NMOS diode MB6 (was 13.8 um)

# Lengths of the bias copies. None = same L as the device it copies (M0 or M3).
# A longer L keeps W above the 2 um minimum when the branch current is small or
# the copied Vov is large. Each W is still calculated at the device's own L and
# Vds, so the mirror ratio stays correct.
L_BIAS = {"MB1": 2e-6, "MB2": None, "MB3": 5e-6, "MB5": 5e-6}

PMOS_CASCODE_BULK = "vin"       # bulk of M5, M6: "vin" (body effect) or "source"
# ----------------------------------------------------------------------------


def vt(vsb):
    """Threshold magnitude with body effect."""
    return VT0 + GAMMA * (math.sqrt(PHI + vsb) - math.sqrt(PHI))


def parallel(a, b):
    return a * b / (a + b)


def pass_gate(w, il):
    """Gate voltage of the pass transistor at load current il."""
    lam = LAMBDA_L / PASS_L
    vov = math.sqrt(2 * (il + I_DIV) * PASS_L / (KP["p"] * w * (1 + lam * (VDD - VOUT))))
    return VDD - VT0 - vov


def print_pass_gates():
    print("Pass transistor gate voltage = OTA output voltage (V)")
    print(f"  {'pick':<8s}{'W (um)':>8s}{'IL = 10 mA':>12s}{'IL = 1 mA':>12s}{'IL = 0':>10s}")
    for name, w in PASS_W.items():
        print(f"  {name:<8s}{w * 1e6:>8.0f}{pass_gate(w, 10e-3):>12.3f}"
              f"{pass_gate(w, 1e-3):>12.3f}{pass_gate(w, 0):>10.3f}")
    print("  IL = 0 is where IQ is measured; the requirements apply at 1 mA and 10 mA.\n")


def unset_inputs():
    names = ["I_T", "I_B", "MARGIN_P", "MARGIN_N", "I_VB2", "I_VCP", "I_VCN",
             "L_VCP_DIODE", "L_VCN_DIODE"]
    missing = [name for name in names if globals()[name] is None]
    for row, values in ROWS.items():
        if values.get("vov") is None and values.get("gm_id") is None:
            missing.append(f'ROWS["{row}"]["vov"] (or "gm_id")')
        if values.get("L") is None:
            missing.append(f'ROWS["{row}"]["L"]')
    return missing


def row(name):
    """Return (Vov, L) of a row."""
    values = ROWS[name]
    vov = values["vov"] if values.get("vov") is not None else 2 / values["gm_id"]
    return vov, values["L"]


def devices():
    """Node voltages and the list of transistors with their operating points."""
    vov_tail, l_tail = row("tail")
    vov_in, l_in = row("input")
    vov_top, l_top = row("top_p")
    vov_pc, l_pc = row("casc_p")
    vov_nc, l_nc = row("casc_n")
    vov_mir, l_mir = row("mirror")
    i_casc = I_B - I_T / 2

    # Tail node: Vcm - Vgs of the input pair, where Vt depends on the node itself
    v_tail = VCM - VT0 - vov_in
    for _ in range(100):
        v_tail = VCM - vt(v_tail) - vov_in

    v_fold = VDD - (vov_top + MARGIN_P)             # sources of M5, M6
    vsb_pc = VDD - v_fold if PMOS_CASCODE_BULK == "vin" else 0.0
    v_a = VT0 + vov_mir                             # gates of M9, M10, drain of M7
    v_x = vov_mir + MARGIN_N                        # drains of M9, M10

    nodes = {
        "VBN": VT0 + vov_tail,
        "VB2": VDD - VT0 - vov_top,
        "VCP": v_fold - vt(vsb_pc) - vov_pc,
        "VCN": v_x + vt(v_x) + vov_nc,
        "tail": v_tail,
        "fold": v_fold,
        "A": v_a,
        "X": v_x,
        "out_max": v_fold - vov_pc,                 # M6 at the edge of saturation
        "out_min": v_x + vov_nc,                    # M8 at the edge of saturation
    }
    vb2, vcp, vcn = nodes["VB2"], nodes["VCP"], nodes["VCN"]

    # name, how many, type, current, Vov, L, |Vds|, |Vsb|
    table = [
        ("M0", 1, "n", I_T, vov_tail, l_tail, v_tail, 0.0),
        ("M1,M2", 2, "n", I_T / 2, vov_in, l_in, v_fold - v_tail, v_tail),
        ("M3,M4", 2, "p", I_B, vov_top, l_top, VDD - v_fold, 0.0),
        ("M5,M6", 2, "p", i_casc, vov_pc, l_pc, v_fold - v_a, vsb_pc),
        ("M7,M8", 2, "n", i_casc, vov_nc, l_nc, v_a - v_x, v_x),
        ("M9,M10", 2, "n", i_casc, vov_mir, l_mir, v_x, 0.0),
        ("MB0", 1, "n", I_REF, vov_tail, l_tail, nodes["VBN"], 0.0),
        ("MB1", 1, "n", I_VB2, vov_tail, L_BIAS["MB1"] or l_tail, vb2, 0.0),
        ("MB2", 1, "p", I_VB2, vov_top, L_BIAS["MB2"] or l_top, VDD - vb2, 0.0),
        ("MB3", 1, "n", I_VCP, vov_tail, L_BIAS["MB3"] or l_tail, vcp, 0.0),
        ("MB4", 1, "p", I_VCP, VDD - vcp - VT0, L_VCP_DIODE, VDD - vcp, 0.0),
        ("MB5", 1, "p", I_VCN, vov_top, L_BIAS["MB5"] or l_top, VDD - vcn, 0.0),
        ("MB6", 1, "n", I_VCN, vcn - VT0, L_VCN_DIODE, vcn, 0.0),
    ]

    result = []
    for name, count, kind, current, vov, length, vds, vsb in table:
        lam = LAMBDA_L / length
        gm = 2 * current / vov
        result.append({
            "name": name, "count": count, "kind": kind, "id": current, "vov": vov,
            "L": length, "vds": vds, "vsb": vsb,
            "W": 2 * current * length / (KP[kind] * vov**2 * (1 + lam * vds)),
            "gm": gm,
            "gmb": gm * GAMMA / (2 * math.sqrt(PHI + vsb)) if vsb > 0 else 0.0,
            "ro": (1 + lam * vds) / (lam * current),
        })
    return nodes, result


def flags(dev):
    notes = []
    if dev["vov"] < VOV_MIN - 1e-9:
        notes.append("Vov < 0.2 V")
    if dev["vds"] < dev["vov"] - 1e-9:
        notes.append("not saturated")
    if not any(abs(dev["L"] * 1e6 - length) < 1e-6 for length in ALLOWED_L_UM):
        notes.append("L not in model")
    if dev["W"] < W_MIN:
        notes.append("W < 2 um")
    return ", ".join(notes)


# instance, row of the table in devices(), drain, gate, source, bulk
CONNECTIONS = [
    ("MB0", "MB0", "vbn", "vbn", "gnd", "gnd"),
    ("MB1", "MB1", "vb2", "vbn", "gnd", "gnd"),
    ("MB2", "MB2", "vb2", "vb2", "vdd", "vdd"),
    ("MB3", "MB3", "vcp", "vbn", "gnd", "gnd"),
    ("MB4", "MB4", "vcp", "vcp", "vdd", "vdd"),
    ("MB5", "MB5", "vcn", "vb2", "vdd", "vdd"),
    ("MB6", "MB6", "vcn", "vcn", "gnd", "gnd"),
    ("M0", "M0", "tail", "vbn", "gnd", "gnd"),
    ("M1", "M1,M2", "f1", "inp", "tail", "gnd"),
    ("M2", "M1,M2", "f2", "inn", "tail", "gnd"),
    ("M3", "M3,M4", "f1", "vb2", "vdd", "vdd"),
    ("M4", "M3,M4", "f2", "vb2", "vdd", "vdd"),
    ("M5", "M5,M6", "a", "vcp", "f1", "vdd"),
    ("M6", "M5,M6", "out", "vcp", "f2", "vdd"),
    ("M7", "M7,M8", "a", "vcn", "x1", "gnd"),
    ("M8", "M7,M8", "out", "vcn", "x2", "gnd"),
    ("M9", "M9,M10", "x1", "a", "gnd", "gnd"),
    ("M10", "M9,M10", "x2", "a", "gnd", "gnd"),
]


def netlist(devs):
    """The OTA as an HSPICE subcircuit with the testbench's pin order.

    f2, x2 (sources of M6 and M8) and tail are pins so that the capacitors in
    the ldo subcircuit can connect to them. The three capacitors inside the OTA
    take their values from .param cbn, cbp and cf1 in the testbench.
    """
    by_name = {dev["name"]: dev for dev in devs}
    lines = ["* Folded-cascode OTA, sizes from folded_cascode.py",
             ".subckt ota inp inn out vdd gnd f2 x2 tail",
             f"Iref vdd vbn {I_REF * 1e6:g}u"]
    for inst, name, drain, gate, source, bulk in CONNECTIONS:
        dev = by_name[name]
        if PMOS_CASCODE_BULK == "source" and inst in ("M5", "M6"):
            bulk = source
        model = "nmos114" if dev["kind"] == "n" else "pmos114"
        lines.append(f"{inst:<5s}{drain:<5s}{gate:<5s}{source:<5s}{bulk:<5s}{model} "
                     f"w={dev['W'] * 1e6:.2f}u l={dev['L'] * 1e6:g}u")
    lines += ["Cbn  vcn  gnd  'cbn'",
              "Cbp  vcp  gnd  'cbp'",
              "Cf1  f1   gnd  'cf1'",
              ".ends ota"]
    return "\n".join(lines)


def main(show_netlist=False):
    print_pass_gates()

    missing = unset_inputs()
    if missing:
        print("Fill in these choices at the top of folded_cascode.py, then run again:")
        for name in missing:
            print(f"  {name}")
        return None

    if I_B <= I_T / 2:
        sys.exit("I_B must be larger than I_T / 2, otherwise the cascode branches carry no current.")

    nodes, devs = devices()
    by_name = {dev["name"]: dev for dev in devs}

    print("Transistors")
    print(f"  {'device':<8s}{'type':<5s}{'Id (uA)':>9s}{'Vov (V)':>9s}{'L (um)':>8s}{'W (um)':>9s}"
          f"{'|Vds| (V)':>11s}{'margin (V)':>12s}{'gm (uS)':>9s}{'ro (kOhm)':>11s}")
    for dev in devs:
        print(f"  {dev['name']:<8s}{dev['kind'].upper():<5s}{dev['id'] * 1e6:>9.2f}{dev['vov']:>9.3f}"
              f"{dev['L'] * 1e6:>8.1f}{dev['W'] * 1e6:>9.2f}{dev['vds']:>11.3f}"
              f"{dev['vds'] - dev['vov']:>12.3f}{dev['gm'] * 1e6:>9.1f}{dev['ro'] / 1e3:>11.0f}"
              f"   {flags(dev)}".rstrip())
    print("  margin = |Vds| - Vov. M6 and M8 are listed at the same voltages as M5 and M7;")
    print("  their real Vov and margins depend on the output voltage (see the table below).\n")

    print("Bias and internal node voltages (V)")
    for name in ["VBN", "VB2", "VCP", "VCN", "tail", "fold", "A", "X"]:
        print(f"  {name:<6s}{nodes[name]:>7.3f}")
    print()

    print(f"Output range with M6 and M8 saturated: {nodes['out_min']:.3f} V to {nodes['out_max']:.3f} V")
    print("M6 and M8 have the widths of M5 and M7 but sit at the output voltage, so channel-length")
    print("modulation changes the Vov they need for the same current:")
    print(f"  {'pick':<8s}{'load':>8s}{'gate (V)':>10s}{'room above (V)':>16s}{'room below (V)':>16s}"
          f"{'M6 Vov (V)':>12s}{'M8 Vov (V)':>12s}")
    m5, m7 = by_name["M5,M6"], by_name["M7,M8"]
    lam_p, lam_n = LAMBDA_L / m5["L"], LAMBDA_L / m7["L"]
    for name, w in PASS_W.items():
        for il in IL_SPEC + [0]:
            gate = pass_gate(w, il)
            above, below = nodes["out_max"] - gate, gate - nodes["out_min"]
            vov6 = m5["vov"] * math.sqrt((1 + lam_p * m5["vds"]) / (1 + lam_p * max(nodes["fold"] - gate, 0)))
            vov8 = m7["vov"] * math.sqrt((1 + lam_n * m7["vds"]) / (1 + lam_n * max(gate - nodes["X"], 0)))
            notes = []
            if min(above, below) < 0:
                notes.append("outside the range")
            if min(vov6, vov8) < VOV_MIN - 1e-9:
                notes.append("Vov < 0.2 V")
            note = "   " + ", ".join(notes) if notes else ""
            if note and il == 0:
                note += " (not a spec point)"
            print(f"  {name:<8s}{il * 1e3:>5.0f} mA{gate:>10.3f}{above:>16.3f}{below:>16.3f}"
                  f"{vov6:>12.3f}{vov8:>12.3f}{note}")
    print()

    if I_B < I_T:
        print("Note: I_B < I_T, so M5 or M6 turns off if the input pair steers the whole tail current.\n")

    iq = 2 * I_B + I_REF + I_VB2 + I_VCP + I_VCN + I_DIV
    ota_area = sum(dev["W"] * dev["L"] * dev["count"] for dev in devs)
    print(f"Supply current at IL = 0: {iq * 1e6:.1f} uA (limit {IQ_MAX * 1e6:.0f} uA), including "
          f"{I_REF * 1e6:.0f} uA reference and {I_DIV * 1e6:.1f} uA divider")
    print(f"OTA and bias transistor area: {ota_area * 1e12:.1f} um^2")
    for name, w in PASS_W.items():
        print(f"  with the {name} pass transistor: {(ota_area + w * PASS_L) * 1e12:.1f} um^2")
    print()

    # Small-signal estimate: Gm = gm1, Rout = cascoded PMOS side || cascoded NMOS side
    m1, m3, m5, m7, m9 = (by_name[n] for n in ["M1,M2", "M3,M4", "M5,M6", "M7,M8", "M9,M10"])
    r_fold = parallel(m3["ro"], m1["ro"])
    r_up = m5["ro"] + r_fold + (m5["gm"] + m5["gmb"]) * m5["ro"] * r_fold
    r_down = m7["ro"] + m9["ro"] + (m7["gm"] + m7["gmb"]) * m7["ro"] * m9["ro"]
    r_out = parallel(r_up, r_down)
    gain = m1["gm"] * r_out
    print(f"OTA DC gain estimate: gm1 * Rout = {m1['gm'] * 1e6:.1f} uS * {r_out / 1e6:.2f} MOhm "
          f"= {gain:.0f} ({20 * math.log10(gain):.1f} dB)")
    print("Load regulation estimate, 2 * (Vg at 1 mA - Vg at 10 mA) / (gain * 9 mA):")
    for name, w in PASS_W.items():
        swing = pass_gate(w, 1e-3) - pass_gate(w, 10e-3)
        print(f"  {name:<8s}{2 * swing / (gain * 9e-3):>8.3f} mV/mA")

    if show_netlist:
        print("\n" + netlist(devs))

    return nodes, devs


if __name__ == "__main__":
    main(show_netlist="--netlist" in sys.argv[1:])