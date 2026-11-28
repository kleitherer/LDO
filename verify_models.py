#!/usr/bin/env python3
"""Check ee114_ngspice.sp against the analytical Level 1 MOSFET equations.

The expected values are computed from the .param values in ee114_hspice.sp
(the HSPICE file is the reference), the simulated values come from ngspice
running ee114_ngspice.sp. Run from anywhere:

    python3 verify_models.py          # all checks, exit code 1 if any fails
    python3 verify_models.py --plot   # also write example_ngspice_iv.png

Checks:
  1. example_ngspice.sp: operating point and the full I-V sweep (L = 1u, Vsb = 0)
  2. body effect: Vth and Id versus Vsb, including forward body bias
  3. channel-length modulation: lambda = 0.1u/L for every length in the HSPICE file
  4. capacitances from an AC analysis: intrinsic (Meyer), overlap and junction
  5. idealized models, m= multiplier, missing w/l guard, BJT/diode models parse
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HSPICE_MODELS = HERE / "ee114_hspice.sp"
NGSPICE_MODELS = HERE / "ee114_ngspice.sp"
EXAMPLE = HERE / "example_ngspice.sp"
EXAMPLE_DATA = HERE / "example_ngspice_dc.txt"

# ngspice defaults that are not in the model file but show up at the terminals
GMIN = 1e-12  # S, conductance ngspice adds across each bulk junction
I_SAT = 1e-14  # A, default junction saturation current (is) of a level 1 MOSFET
V_T = 8.617333e-5 * 298.15  # thermal voltage at 25 C

REL_TOL = 1e-6  # pass limit on relative error
SUFFIX = {"meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}


# ----------------------------------------------------------------------------
# Reference parameters, read from the untouched HSPICE model file
# ----------------------------------------------------------------------------
def spice_number(text):
    match = re.fullmatch(r"([-+]?[0-9.]+(?:e[-+]?[0-9]+)?)(meg|[kmunpf])?", text.lower())
    if not match:
        raise ValueError(f"cannot read SPICE number {text!r}")
    return float(match.group(1)) * SUFFIX.get(match.group(2), 1.0)


def read_hspice_params(path):
    params = {}
    for line in path.read_text().splitlines():
        if line.lower().startswith(".param"):
            for name, value in re.findall(r"(\w+)\s*=\s*(\S+)", line[len(".param"):]):
                params[name.lower()] = spice_number(value)
    return params


class Device:
    """Level 1 hand equations. Voltages and currents are magnitudes, so the same
    formulas serve NMOS (sign=+1) and PMOS (sign=-1)."""

    def __init__(self, params, prefix, ideal=False):
        get = lambda name: params[f"{prefix}_{name}"]
        self.sign = 1 if prefix == "n" else -1
        self.model = f"{prefix}mos114" + ("_ideal" if ideal else "")
        self.vto = abs(get("vto"))
        self.kp, self.gamma, self.phi, self.cox = get("kp"), get("gamma"), get("phi"), get("cox")
        self.lambda_l = 0.0 if ideal else get("lambda")  # lambda = lambda_l / L
        # ee114_hspice.sp sets both cgdo and cgso from *_cgso
        self.cgso = self.cgdo = 0.0 if ideal else get("cgso")
        self.cj = 0.0 if ideal else get("cj")
        self.cjsw = 0.0 if ideal else get("cjsw")
        self.pb, self.mj, self.mjsw, self.hdif = get("pb"), get("mj"), get("mjsw"), get("hdif")

    def vth(self, vsb):
        vsb = np.asarray(vsb, dtype=float)
        root = np.sqrt(self.phi)
        reverse = np.sqrt(np.maximum(self.phi + vsb, 0.0))
        forward = np.maximum(root + vsb / (2 * root), 0.0)
        return self.vto + self.gamma * (np.where(vsb >= 0, reverse, forward) - root)

    def ids(self, w, l, vgs, vds, vsb=0.0):
        vgs, vds = np.asarray(vgs, dtype=float), np.asarray(vds, dtype=float)
        vov = vgs - self.vth(vsb)
        beta = self.kp * w / l
        triode = beta * (vov - vds / 2) * vds
        saturation = beta / 2 * vov**2
        channel = np.where(vds < vov, triode, saturation) * (1 + self.lambda_l / l * vds)
        return np.where(vov <= 0, 0.0, channel)

    def small_signal_sat(self, w, l, vgs, vds, vsb=0.0):
        vov = vgs - self.vth(vsb)
        beta, lam = self.kp * w / l, self.lambda_l / l
        gm = beta * vov * (1 + lam * vds)
        gds = beta / 2 * vov**2 * lam
        gmb = gm * self.gamma / (2 * np.sqrt(self.phi + vsb))
        return gm, gds, gmb

    def junction_cap(self, w, v_reverse):
        """HSPICE acm=3, GEO=0 geometry: AD = 2*hdif*W, PD = 4*hdif + W (cjgate=0)."""
        area, perimeter = 2 * self.hdif * w, 4 * self.hdif + w
        return (self.cj * area / (1 + v_reverse / self.pb) ** self.mj
                + self.cjsw * perimeter / (1 + v_reverse / self.pb) ** self.mjsw)


def junction_leakage(v_reverse):
    """Drain-bulk junction current that ngspice adds to the drain current."""
    v_reverse = np.asarray(v_reverse, dtype=float)
    # ngspice uses exactly -is once the junction is more than 3*Vt reverse biased
    diode = np.where(v_reverse >= 3 * V_T, 1.0, 1 - np.exp(-v_reverse / V_T))
    return GMIN * v_reverse + I_SAT * diode


# ----------------------------------------------------------------------------
# Running ngspice
# ----------------------------------------------------------------------------
class NgspiceError(RuntimeError):
    pass


BAD_LOG = re.compile(r"unrecognized parameter|no such parameter|^\s*error|fatal|singular matrix",
                     re.IGNORECASE | re.MULTILINE)


def run_ngspice(deck, cwd):
    result = subprocess.run(["ngspice", "-b", str(deck)], cwd=cwd, capture_output=True, text=True)
    log = result.stdout + result.stderr
    if result.returncode != 0 or BAD_LOG.search(log):
        raise NgspiceError(f"ngspice failed on {deck} (exit code {result.returncode}):\n{log}")
    return log


def run_text(netlist, workdir, name):
    deck = Path(workdir) / name
    deck.write_text(netlist)
    return run_ngspice(deck, workdir)


def printed_values(log):
    """Values from ngspice 'print' lines of the form 'name = 1.234e-05'."""
    values = {}
    for name, number in re.findall(r"^(\S+) = (\S+)\s*$", log, re.MULTILINE):
        try:
            values[name.lower()] = float(number)
        except ValueError:
            pass
    return values


def header(title):
    return f"* {title}\n.include \"{NGSPICE_MODELS}\"\n"


# ----------------------------------------------------------------------------
# Result bookkeeping
# ----------------------------------------------------------------------------
class Report:
    def __init__(self):
        self.failures = 0

    def check(self, label, simulated, expected, abs_tol, note=""):
        simulated = np.atleast_1d(np.asarray(simulated, dtype=float))
        expected = np.atleast_1d(np.asarray(expected, dtype=float))
        error = np.abs(simulated - expected)
        limit = REL_TOL * np.abs(expected) + abs_tol
        ok = bool(np.all(error <= limit)) and simulated.size > 0
        relative = error[expected != 0] / np.abs(expected[expected != 0])
        worst = f"max rel err {relative.max():.1e}" if relative.size else f"max abs err {error.max():.1e}"
        self.line(ok, f"{label:<58s} {simulated.size:5d} pts  {worst}{'  ' + note if note else ''}")

    def line(self, ok, text):
        self.failures += not ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {text}")


# ----------------------------------------------------------------------------
# Checks
# ----------------------------------------------------------------------------
def check_example(report, nmos, pmos):
    print("1. example_ngspice.sp (W/L = 10u/1u, Vsb = 0)")
    log = run_ngspice(EXAMPLE.name, HERE)
    op = printed_values(log)
    w, l = 10e-6, 1e-6
    for name, dev in (("xmn1", nmos), ("xmp1", pmos)):
        get = lambda quantity: abs(op[f"@m.{name}.m0[{quantity}]"])
        gm, gds, gmb = dev.small_signal_sat(w, l, 1.0, 1.0)
        expected = [dev.ids(w, l, 1.0, 1.0) + junction_leakage(1.0), dev.vth(0.0), 1.0 - dev.vth(0.0),
                    gm, gds, gmb]
        simulated = [get(q) for q in ("id", "von", "vdsat", "gm", "gds", "gmbs")]
        # ngspice prints 7 significant digits here, hence the looser limit
        error = np.abs(np.array(simulated) - np.array(expected)) / np.abs(expected)
        report.line(bool(np.all(error < 1e-6)),
                    f"{dev.model + ' op point: id, vth, vdsat, gm, gds, gmb':<58s} {6:5d} pts  "
                    f"max rel err {error.max():.1e}")

    vds, vgs, id_n, id_p = np.loadtxt(EXAMPLE_DATA, skiprows=1).T
    for dev, simulated in ((nmos, id_n), (pmos, id_p)):
        channel = dev.ids(w, l, vgs, vds)
        raw = np.abs(simulated - channel).max()
        report.check(f"{dev.model} I-V sweep, Vgs 0.25..4.75 V, Vds 0..5 V", simulated,
                     channel + junction_leakage(vds), abs_tol=1e-15,
                     note=f"(before adding junction leakage: max |dI| {raw:.1e} A)")
    return vds, vgs, id_n, id_p


def check_body_effect(report, nmos, pmos, workdir):
    print("2. body effect (W/L = 10u/2u, Vgs = 1.5 V, Vds = 2 V, Vsb = -0.3..3 V)")
    w, l, vgs, vds = 10e-6, 2e-6, 1.5, 2.0
    for dev in (nmos, pmos):
        s = dev.sign
        start, stop = sorted((s * -3.0, s * 0.3))
        out = f"body_{dev.model}.txt"
        run_text(header("body effect") + f"""
x1 d g 0 b {dev.model} w={w} l={l}
vg g 0 {s * vgs}
vd d 0 {s * vds}
vb b 0 0
.control
save @m.x1.m0[id] @m.x1.m0[von]
dc vb {start} {stop} 0.05
set numdgt=12
set wr_singlescale
wrdata {out} @m.x1.m0[id] @m.x1.m0[von]
.endc
.end
""", workdir, f"body_{dev.model}.sp")
        vb, current, von = np.loadtxt(Path(workdir) / out).T
        vsb = -s * vb
        report.check(f"{dev.model} Vth(Vsb)", np.abs(von), dev.vth(vsb), abs_tol=1e-12)
        report.check(f"{dev.model} Id(Vsb)", current,
                     dev.ids(w, l, vgs, vds, vsb) + junction_leakage(vds + vsb), abs_tol=1e-15)


def check_lambda(report, nmos, pmos, lengths, workdir):
    print(f"3. channel-length modulation, {len(lengths)} lengths from ee114_hspice.sp "
          f"({min(lengths) * 1e6:g}u..{max(lengths) * 1e6:g}u)")
    w, vgs, vds = 10e-6, 1.5, 2.0
    for dev in (nmos, pmos):
        s = dev.sign
        instances = "".join(f"x{i} d g 0 0 {dev.model} w={w} l={l}\n" for i, l in enumerate(lengths))
        prints = "".join(f"print @m.x{i}.m0[id] @m.x{i}.m0[gds]\n" for i in range(len(lengths)))
        log = run_text(header("lambda versus L") + f"""
{instances}vg g 0 {s * vgs}
vd d 0 {s * vds}
.control
set numdgt=12
op
{prints}.endc
.end
""", workdir, f"lambda_{dev.model}.sp")
        op = printed_values(log)
        current = np.array([op[f"@m.x{i}.m0[id]"] for i in range(len(lengths))])
        gds = np.array([op[f"@m.x{i}.m0[gds]"] for i in range(len(lengths))])
        length = np.array(lengths)
        report.check(f"{dev.model} Id(L)", current,
                     dev.ids(w, length, vgs, vds) + junction_leakage(vds), abs_tol=1e-15)
        # Id = I0*(1 + lambda*Vds) and gds = I0*lambda  =>  lambda = gds / (Id - gds*Vds)
        channel = current - junction_leakage(vds)
        report.check(f"{dev.model} lambda extracted from gds and Id", gds / (channel - gds * vds),
                     dev.lambda_l / length, abs_tol=0.0)


CAP_CASES = [  # label, Vgs, Vds, Vsb (magnitudes)
    ("saturation", 1.5, 2.0, 0.0),
    ("saturation, Vsb = 1 V", 2.0, 2.0, 1.0),
    ("triode, Vds = 0", 2.0, 0.0, 0.0),
    ("accumulation", -1.0, 0.0, 0.0),
]
CAP_SIZES = [(10e-6, 1e-6), (20e-6, 2e-6)]


def expected_caps(dev, w, l, label, vds, vsb):
    cox_wl = dev.cox * w * l
    if label.startswith("saturation"):
        cgs, cgd, cgb = 2 / 3 * cox_wl, 0.0, 0.0
    elif label.startswith("triode"):
        cgs, cgd, cgb = cox_wl / 2, cox_wl / 2, 0.0
    else:
        cgs, cgd, cgb = 0.0, 0.0, cox_wl
    return {"cgs": cgs + dev.cgso * w, "cgd": cgd + dev.cgdo * w, "cgb": cgb,
            "cdb": dev.junction_cap(w, vds + vsb), "csb": dev.junction_cap(w, vsb)}


def check_capacitances(report, devices, workdir, title):
    """Each device is simulated three times with 1 V AC on the gate (a), drain (b)
    or source (c). The imaginary part of the current into another terminal's
    source, divided by 2*pi*f, is the capacitance between the two terminals."""
    print(title)
    freq = 1e6
    for dev in devices:
        s = dev.sign
        cases = [(w, l, *case) for w, l in CAP_SIZES for case in CAP_CASES]
        netlist, lets = [], []
        for k, (w, l, _, vgs, vds, vsb) in enumerate(cases):
            bias = {"g": s * (vsb + vgs), "d": s * (vsb + vds), "s": s * vsb, "b": 0.0}
            for copy, driven in (("a", "g"), ("b", "d"), ("c", "s")):
                n = f"{k}{copy}"
                netlist.append(f"x{n} d{n} g{n} s{n} b{n} {dev.model} w={w} l={l}")
                for terminal, value in bias.items():
                    ac = " ac 1" if terminal == driven else ""
                    netlist.append(f"v{terminal}{n} {terminal}{n} 0 dc {value}{ac}")
            for name, source in (("cgs", f"vs{k}a"), ("cgd", f"vd{k}a"), ("cgb", f"vb{k}a"),
                                 ("cdb", f"vb{k}b"), ("csb", f"vb{k}c")):
                lets.append(f"let {name}_{k} = imag({source}#branch)/(2*pi*{freq})\nprint {name}_{k}")
        log = run_text(header("capacitances from AC analysis") + "\n".join(netlist) + f"""
.control
set numdgt=12
ac lin 1 {freq} {freq}
{chr(10).join(lets)}
.endc
.end
""", workdir, f"caps_{dev.model}.sp")
        values = printed_values(log)
        for name, what in (("cgs", "Cgs (intrinsic + overlap)"), ("cgd", "Cgd (intrinsic + overlap)"),
                           ("cgb", "Cgb"), ("cdb", "Cdb junction"), ("csb", "Csb junction")):
            simulated = [values[f"{name}_{k}"] for k in range(len(cases))]
            expected = [expected_caps(dev, w, l, label, vds, vsb)[name]
                        for w, l, label, _, vds, vsb in cases]
            report.check(f"{dev.model} {what}", simulated, expected, abs_tol=1e-20)


def check_ideal_and_multiplier(report, params, nmos, workdir):
    print("5. idealized models, multiplier, guards")
    w, l, vgs, vds = 10e-6, 1e-6, 1.0, 1.0
    for prefix in ("n", "p"):
        dev = Device(params, prefix, ideal=True)
        s = dev.sign
        log = run_text(header("ideal model") + f"""
x1 d g 0 0 {dev.model} w={w} l={l}
vg g 0 {s * vgs}
vd d 0 {s * vds}
.control
set numdgt=12
op
print @m.x1.m0[id] @m.x1.m0[gds] @m.x1.m0[cgs] @m.x1.m0[cgd] @m.x1.m0[cbd] @m.x1.m0[cbs]
.endc
.end
""", workdir, f"ideal_{dev.model}.sp")
        op = printed_values(log)
        simulated = [op[f"@m.x1.m0[{q}]"] for q in ("id", "gds", "cgs", "cgd", "cbd", "cbs")]
        expected = [dev.ids(w, l, vgs, vds) + junction_leakage(vds), 0.0,
                    2 / 3 * dev.cox * w * l, 0.0, 0.0, 0.0]
        report.check(f"{dev.model}: id, gds=0, cgs, cgd=cbd=cbs=0", simulated, expected, abs_tol=1e-20)

    log = run_text(header("multiplier") + f"""
x1 d g 0 0 nmos114 w={w} l={l} m=4
vg g 0 {vgs}
vd d 0 {vds}
.control
set numdgt=12
op
print @m.x1.m0[id] @m.x1.m0[cgs] @m.x1.m0[cbd]
.endc
.end
""", workdir, "multiplier.sp")
    op = printed_values(log)
    caps = expected_caps(nmos, w, l, "saturation", vds, 0.0)
    report.check("nmos114 m=4: id, cgs, cbd are 4x a single device",
                 [op[f"@m.x1.m0[{q}]"] for q in ("id", "cgs", "cbd")],
                 [4 * (nmos.ids(w, l, vgs, vds) + junction_leakage(vds)), 4 * caps["cgs"], 4 * caps["cdb"]],
                 abs_tol=1e-20)

    for label, instance in (("missing w is rejected", "x1 d g 0 0 nmos114 l=1u"),
                            ("missing l is rejected", "x1 d g 0 0 nmos114 w=10u"),
                            ("M-prefix instance is rejected", "m1 d g 0 0 nmos114 w=10u l=1u")):
        try:
            run_text(header("guard") + f"{instance}\nvg g 0 1\nvd d 0 1\n.control\nop\n.endc\n.end\n",
                     workdir, "guard.sp")
            report.line(False, f"{label}: ngspice accepted '{instance}'")
        except NgspiceError:
            report.line(True, label)

    log = run_text(header("bjt and diode models") + """
q1 c1 b1 0 npn
q2 c2 b2 0 pnp
d1 0 nw dwell area=100p
vc1 c1 0 1
vc2 c2 0 -1
ib1 0 b1 1u
ib2 b2 0 1u
vw nw 0 1
.control
set numdgt=12
op
print i(vc1) i(vc2) @d1[cd]
.endc
.end
""", workdir, "bjt_diode.sp")
    op = printed_values(log)
    ok = (abs(op["i(vc1)"]) > 50e-6 and abs(op["i(vc2)"]) > 25e-6
          and abs(op["@d1[cd]"] / (1e-4 * 100e-12 / np.sqrt(1 + 1 / 0.8)) - 1) < 1e-6)
    report.line(ok, "npn, pnp, dwell models load; dwell Cj = cjo*area/sqrt(1 + Vr/0.8)")


def plot_example(nmos, pmos, vds, vgs, id_n, id_p):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharex=True)
    for ax, dev, current in zip(axes, (nmos, pmos), (id_n, id_p)):
        for value in np.unique(vgs):
            row = vgs == value
            ax.plot(vds[row], current[row] * 1e3, color="tab:blue", lw=1.2)
            ax.plot(vds[row][::25], dev.ids(10e-6, 1e-6, value, vds[row][::25]) * 1e3,
                    ".", color="tab:orange", ms=4)
            ax.annotate(f"{value:g} V", (5.0, current[row][-1] * 1e3), fontsize=7,
                        xytext=(3, 0), textcoords="offset points", va="center")
        ax.set_title(f"{dev.model}, W/L = 10u/1u")
        ax.set_xlabel("|Vds| (V)")
        ax.set_ylabel("|Id| (mA)")
        ax.set_xlim(0, 5.45)
        ax.grid(alpha=0.3)
    axes[0].plot([], [], color="tab:blue", label="ngspice")
    axes[0].plot([], [], ".", color="tab:orange", label="Level 1 hand equations")
    axes[0].legend(title="curves labelled with |Vgs|", loc="upper left", fontsize=8, title_fontsize=8)
    fig.tight_layout()
    path = HERE / "example_ngspice_iv.png"
    fig.savefig(path, dpi=150)
    print(f"Plot written to {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plot", action="store_true", help="write example_ngspice_iv.png")
    args = parser.parse_args()

    params = read_hspice_params(HSPICE_MODELS)
    nmos, pmos = Device(params, "n"), Device(params, "p")
    lengths = sorted(value for name, value in params.items() if re.fullmatch(r"l\d+", name))
    version = subprocess.run(["ngspice", "--version"], capture_output=True, text=True).stdout
    found = re.search(r"ngspice-\S+", version)
    print(f"Reference parameters: {HSPICE_MODELS.name}   Simulated: {NGSPICE_MODELS.name} "
          f"with {found.group(0) if found else 'ngspice (unknown version)'}")
    print(f"Pass limit: relative error <= {REL_TOL:g}\n")

    report = Report()
    with tempfile.TemporaryDirectory() as workdir:
        sweep = check_example(report, nmos, pmos)
        check_body_effect(report, nmos, pmos, workdir)
        check_lambda(report, nmos, pmos, lengths, workdir)
        check_capacitances(report, (nmos, pmos), workdir,
                           "4. capacitances from AC analysis (10u/1u and 20u/2u; saturation, triode, "
                           "accumulation)")
        check_ideal_and_multiplier(report, params, nmos, workdir)

    print(f"\n{'ALL CHECKS PASSED' if not report.failures else f'{report.failures} CHECK(S) FAILED'}")
    if args.plot:
        plot_example(nmos, pmos, *sweep)
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
