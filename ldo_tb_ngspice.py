#!/usr/bin/env python3
"""Run the project LDO testbench in ngspice.

The HSPICE testbench (ldo_tb_updated.sp by default) stays the only place where
the design is edited, and it is the file to submit. This script never changes
it. It writes an ngspice copy into ngspice_out/<testbench name>/, runs it and prints:

  * the Table 1 quantities with pass/fail,
  * the operating point of every transistor at IL = 0, 1 and 10 mA.

    python3 ldo_tb_ngspice.py                 # uses ldo_tb_updated.sp
    python3 ldo_tb_ngspice.py my_tb.sp --plot # also writes PSRR / loop gain / transient plots

What is converted: the model include, the HSPICE-only .option line, and
MOSFETs (M... nmos114/pmos114 become X... subcircuit calls, see
ee114_ngspice.sp). The analyses and .measure statements are replaced by the
ngspice equivalents below. Everything else is copied as is.

These are ngspice results. The numbers that count are the ones from HSPICE.
"""

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE / "ee114_ngspice.sp"
OUT_DIR = HERE / "ngspice_out"

MOS_MODELS = {"nmos114", "pmos114", "nmos114_ideal", "pmos114_ideal"}
REPLACED = {".option", ".options", ".op", ".dc", ".ac", ".tran", ".measure", ".meas",
            ".probe", ".print", ".plot", ".end"}
# Fingerprint of the analysis and .measure statements this script reproduces.
# If the course updates the testbench, the script warns instead of silently
# running different analyses.
KNOWN_ANALYSES = "f5075cb99546"

LOADS = (("1m", "1 mA"), ("10m", "10 mA"))


# ----------------------------------------------------------------------------
# HSPICE testbench -> ngspice deck
# ----------------------------------------------------------------------------
def statements(text):
    """Group physical lines into statements ('+' lines continue the previous one)."""
    groups = []
    for line in text.splitlines():
        if line.lstrip().startswith("+") and groups:
            groups[-1].append(line)
        else:
            groups.append([line])
    return groups


def convert(text, models_path):
    kept, replaced = [], []
    for lines in statements(text):
        flat = " ".join(part.strip().lstrip("+") for part in lines).lower()
        tokens = re.split(r"[\s=]+", flat)
        keyword = tokens[0] if tokens else ""
        if keyword in (".inc", ".include") and "ee114_hspice" in flat:
            kept.append(f'.include "{models_path}"')
        elif keyword in REPLACED:
            replaced.append(" ".join(flat.split()))
        elif keyword.startswith("m") and MOS_MODELS & set(tokens):
            indent = len(lines[0]) - len(lines[0].lstrip())
            kept.append(lines[0][:indent] + "X" + lines[0][indent:])
            kept.extend(lines[1:])
        else:
            kept.extend(lines)
    return "\n".join(kept).rstrip() + "\n", replaced


def analyses_fingerprint(replaced):
    relevant = [s for s in replaced if not s.startswith((".option", ".end"))]
    return hashlib.sha1("\n".join(relevant).encode()).hexdigest()[:12]


def control_block():
    ac_sections = []
    for tag, label in LOADS:
        ac_sections.append(f"""
* ---- AC at IL = {label} (HSPICE: .ac dec 100 1 1g sweep il_ac 1m 10m 9m) ----
alter il_p dc = {tag}
alter il_l dc = {tag}
ac dec 100 1 1g
let psrr_db = -db(v(vout_p))
let t_db = db(v(t_l))
let t_ph = ph(v(t_l))
let gate_dbv = db(v(xl.gate))
let fb_dbv = db(v(fb_l))
meas ac psrr_1k_{tag}    find psrr_db at=1k
meas ac psrr_1meg_{tag}  find psrr_db at=1meg
meas ac psrr_worst_{tag} min psrr_db from=1k to=1meg
meas ac t0_db_{tag}      find t_db at=10
meas ac f_ugf_{tag}      when t_db=0 cross=1
meas ac ph_ugf_{tag}     find t_ph when t_db=0 cross=1
meas ac gate_db_{tag}    find gate_dbv at=10
meas ac fb_db_{tag}      find fb_dbv at=10
let pm_{tag} = 180 + ph_ugf_{tag}
let aota_db_{tag} = gate_db_{tag} - fb_db_{tag}
print pm_{tag} aota_db_{tag}
wrdata ac_{tag}.txt psrr_db t_db t_ph
""")
    return f"""
.control
set units=degrees
set wr_singlescale

* ---- Operating points: instance t is at IL = 1 mA (then 10 mA), instance q at IL = 0 ----
op
echo OPSTART 1m
show m : w l m id vgs vds von
alter il_t dc = 10m
op
echo OPSTART 10m
show m : w l m id vgs vds von
alter il_t dc = 1m
echo OPEND

* ---- DC load sweep (HSPICE: .dc Il_t 0.5m 10.5m 0.1m) ----
* reltol is tightened here because supply currents are read from source branches
option reltol=1e-6
dc il_t 0.5m 10.5m 0.1m
meas dc vout_1m  find v(vout_t) at=1m
meas dc vout_10m find v(vout_t) at=10m
meas dc iin_1m   find i(vin_t) at=1m
meas dc iin_10m  find i(vin_t) at=10m
meas dc iin_0m   find i(vin_q) at=1m
let load_reg = (vout_1m - vout_10m)/9m
let iq_1m = -iin_1m - 1m
let iq_10m = -iin_10m - 10m
let iq = -iin_0m
print load_reg iq_1m iq_10m iq
wrdata dc.txt v(vout_t)
option reltol=1e-3
{"".join(ac_sections)}
alter il_p dc = 1m
alter il_l dc = 1m

* ---- Load step (HSPICE: .tran 0.5n 8u) ----
tran 0.5n 8u 0 0.5n
meas tran vout_pre  avg v(vout_t) from=1.5u to=2u
meas tran vmin      min v(vout_t) from=2u   to=5u
meas tran vmax      max v(vout_t) from=5u   to=8u
meas tran vout_post avg v(vout_t) from=7.5u to=8u
let dv_under = vout_pre - vmin
let dv_over = vmax - vout_post
let dv_tr = dv_under + dv_over
print dv_under dv_over dv_tr
wrdata tran.txt v(vout_t) v(xt.gate)
.endc

.end
"""


# ----------------------------------------------------------------------------
# Reading the ngspice log
# ----------------------------------------------------------------------------
def read_measurements(log):
    values = {}
    for name, number in re.findall(r"^(\w+)\s+=\s+([-+0-9.eE]+)", log, re.MULTILINE):
        try:
            values[name] = float(number)
        except ValueError:
            pass
    return values


def read_operating_points(log):
    """{load tag: {device path: {parameter: value}}} from the 'show m' tables."""
    result = {}
    for tag, block in re.findall(r"OPSTART (\w+)\n(.*?)(?=OPSTART|OPEND)", log, re.DOTALL):
        devices, columns = {}, []
        for line in block.splitlines():
            fields = line.split()
            if not fields or fields[0].startswith("Mos"):
                continue
            if fields[0] == "device":
                columns = fields[1:]
                for name in columns:
                    devices[name] = {}
            elif columns and len(fields) == len(columns) + 1:
                for name, value in zip(columns, fields[1:]):
                    devices[name][fields[0]] = value
        result[tag] = devices
    return result


def operating_point_rows(op):
    """One row per transistor and load. ngspice reports PMOS vgs/vds as magnitudes."""
    rows = []
    sources = (("0 mA", "1m", "xq."), ("1 mA", "1m", "xt."), ("10 mA", "10m", "xt."))
    for load, tag, instance in sources:
        for path, data in op.get(tag, {}).items():
            if not path.startswith("m." + instance):
                continue
            name = path[len("m." + instance):].removesuffix(".m0")
            parts = name.split(".")
            parts[-1] = parts[-1].removeprefix("x")  # undo the X added by convert()
            vov = float(data["vgs"]) - abs(float(data["von"]))
            vds = float(data["vds"])
            w, l, mult = float(data["w"]), float(data["l"]), float(data["m"])
            rows.append({
                "name": ".".join(parts), "type": "P" if data["model"].endswith("pch") else "N",
                "w_um": w * 1e6, "l_um": l * 1e6, "m": mult, "area_um2": w * l * mult * 1e12,
                "load": load, "id": float(data["id"]), "vov": vov, "vds": vds, "margin": vds - vov,
            })
    return rows


# ----------------------------------------------------------------------------
# Reporting
# ----------------------------------------------------------------------------
def worst(values, names, pick):
    found = [values[n] for n in names if n in values]
    return pick(found) if len(found) == len(names) else None


def specification_rows(values):
    """Table 1 quantities as (label, value or None, unit, text of the limit, pass?)."""
    get = values.get
    both = lambda stem: [f"{stem}_{tag}" for tag, _ in LOADS]
    pm = worst(values, both("pm"), min)
    pm_wrapped = any(get(n, 0) > 180 for n in both("pm"))
    scale = lambda value, factor: None if value is None else value * factor
    rows = [
        ("VOUT at IL = 1 mA", get("vout_1m"), "V", "3.267 .. 3.333",
         lambda v: 3.267 <= v <= 3.333),
        ("Phase margin (worse load)", pm, "deg", ">= 45, not above 180",
         lambda v: v >= 45 and not pm_wrapped),
        ("Quiescent current, IL = 0", scale(get("iq"), 1e6), "uA", "<= 500", lambda v: v <= 500),
        ("Load regulation", get("load_reg"), "mV/mA", "<= 1", lambda v: v <= 1),
        ("PSRR at 1 kHz (worse load)", worst(values, both("psrr_1k"), min), "dB", ">= 40",
         lambda v: v >= 40),
        ("PSRR at 1 MHz (worse load)", worst(values, both("psrr_1meg"), min), "dB", ">= 10",
         lambda v: v >= 10),
        ("Droop", scale(get("dv_under"), 1e3), "mV", "<= 660", lambda v: v <= 660),
        ("Overshoot", scale(get("dv_over"), 1e3), "mV", "<= 660", lambda v: v <= 660),
    ]
    return [(label, value, unit, limit, value is not None and test(value))
            for label, value, unit, limit, test in rows]


def print_specifications(values):
    print("Table 1 quantities")
    all_ok = True
    for label, value, unit, limit, ok in specification_rows(values):
        text = "no result" if value is None else f"{value:.4g} {unit}"
        all_ok &= ok
        print(f"  {label:<28s}{text:>16s}   limit {limit:<22s}{'PASS' if ok else 'FAIL'}")
    print("  Not checked here: MP gate area <= 10,000 um^2, added capacitance <= 50 pF.")

    print("\nOther testbench measurements")
    extras = [("PSRR worst, 1 kHz..1 MHz (FoM)", "psrr_worst", "dB", 1),
              ("Phase margin", "pm", "deg", 1), ("Unity-gain frequency", "f_ugf", "MHz", 1e-6),
              ("Loop gain at 10 Hz", "t0_db", "dB", 1), ("OTA gain at 10 Hz", "aota_db", "dB", 1)]
    print(f"  {'':<46s}" + "".join(f"{'IL = ' + label:>14s}" for _, label in LOADS))
    for label, stem, unit, factor in extras:
        cells = "".join(f"{values[f'{stem}_{tag}'] * factor:>14.4g}" if f"{stem}_{tag}" in values
                        else f"{'no result':>14s}" for tag, _ in LOADS)
        print(f"  {label + ' (' + unit + ')':<46s}{cells}")
    singles = [("VOUT at IL = 10 mA (V)", "vout_10m", 1), ("Droop + overshoot (mV)", "dv_tr", 1e3),
               ("Supply current minus load, IL = 1 mA (uA)", "iq_1m", 1e6),
               ("Supply current minus load, IL = 10 mA (uA)", "iq_10m", 1e6)]
    for label, name, factor in singles:
        text = f"{values[name] * factor:.4g}" if name in values else "no result"
        print(f"  {label:<46s}{text:>14s}")
    return all_ok


def print_operating_points(rows):
    print("\nOperating points (Vov = |Vgs| - |Vth|, margin = |Vds| - Vov)")
    print(f"  {'device':<16s}{'':3s}{'W/L (um)':>12s}{'m':>4s}{'IL':>8s}{'Id (uA)':>12s}"
          f"{'Vov (V)':>11s}{'|Vds| (V)':>11s}{'margin (V)':>12s}")
    for row in rows:
        notes = []
        if row["vov"] < 0.2:
            notes.append("Vov < 0.2 V" if row["vov"] > 0 else "off")
        if row["margin"] < 0 and row["vov"] > 0:
            notes.append("not saturated")
        size = f"{row['w_um']:g}/{row['l_um']:g}"
        print(f"  {row['name']:<16s}{row['type']:3s}{size:>12s}{row['m']:>4g}{row['load']:>8s}"
              f"{row['id'] * 1e6:>12.4g}{row['vov']:>11.3f}{row['vds']:>11.3f}{row['margin']:>12.3f}"
              f"{'   ' + ', '.join(notes) if notes else ''}")
    area = sum(row["area_um2"] for row in rows if row["load"] == "1 mA")
    print(f"  Total transistor area (sum of W*L*m): {area:.1f} um^2")
    print("  The handout applies its requirements at IL = 1 mA and 10 mA; IL = 0 is the IQ measurement.")


def plot(out_dir, stem):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    fig, ax = plt.subplots(2, 2, figsize=(12, 8))
    for tag, label in LOADS:
        freq, psrr, t_db, t_ph = np.loadtxt(out_dir / f"ac_{tag}.txt").T
        ax[0, 0].semilogx(freq, psrr, label=f"IL = {label}")
        ax[0, 1].semilogx(freq, t_db, label=f"IL = {label}")
        ax[1, 1].semilogx(freq, t_ph, label=f"IL = {label}")
    ax[0, 0].set(title="PSRR", xlabel="Frequency (Hz)", ylabel="PSRR (dB)")
    ax[0, 1].set(title="Loop gain magnitude", xlabel="Frequency (Hz)", ylabel="|T| (dB)")
    ax[0, 1].axhline(0, color="gray", lw=0.8)
    ax[1, 1].set(title="Loop gain phase", xlabel="Frequency (Hz)", ylabel="Phase (deg)")
    ax[1, 1].axhline(-180, color="gray", lw=0.8)
    time, vout, _ = np.loadtxt(out_dir / "tran.txt").T
    ax[1, 0].plot(time * 1e6, vout)
    ax[1, 0].set(title="Load step, 1 mA -> 10 mA -> 1 mA", xlabel="Time (us)", ylabel="VOUT (V)")
    for a in ax.flat:
        a.grid(True, which="both", alpha=0.3)
    for a in (ax[0, 0], ax[0, 1], ax[1, 1]):
        a.legend()
    fig.suptitle(f"{stem} (ngspice)")
    fig.tight_layout()
    path = out_dir / f"{stem}_ngspice.png"
    fig.savefig(path, dpi=150)
    print(f"\nPlot written to {path}")


def main():
    parser = argparse.ArgumentParser(description="Run the project LDO testbench in ngspice.")
    parser.add_argument("testbench", nargs="?", default="ldo_tb_updated.sp",
                        help="HSPICE testbench with the design (default: ldo_tb_updated.sp)")
    parser.add_argument("--plot", action="store_true", help="write PSRR, loop gain and transient plots")
    args = parser.parse_args()

    source = Path(args.testbench)
    if not source.is_absolute() and not source.exists():
        source = HERE / source
    out_dir = OUT_DIR / source.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    netlist, replaced = convert(source.read_text(), os.path.relpath(MODELS, out_dir))
    deck = out_dir / f"{source.stem}_ngspice.sp"
    deck.write_text(f"* ngspice copy of {source.name}, generated by {Path(__file__).name}. "
                    f"Edit {source.name}, not this file.\n" + netlist + control_block())
    if analyses_fingerprint(replaced) != KNOWN_ANALYSES:
        print(f"WARNING: the analysis / .measure section of {source.name} differs from the version this\n"
              f"script was written for. The ngspice analyses below may not match it any more.\n")

    result = subprocess.run(["ngspice", "-b", deck.name], cwd=out_dir, capture_output=True, text=True)
    log = result.stdout + result.stderr
    (out_dir / f"{source.stem}_ngspice.lis").write_text(log)
    print(f"{source.name} -> {OUT_DIR.name}/{source.stem}/{deck.name}   "
          f"(ngspice results, log in {deck.stem}.lis)\n")

    problems = sorted(set(re.findall(r"^.*(?:[Ee]rror|failed|singular|[Tt]imestep too small|"
                                     r"unrecognized|Undefined parameter).*$", log, re.MULTILINE)))
    if problems or result.returncode != 0:
        print("ngspice reported problems (results below may be incomplete):")
        for line in problems[:15]:
            print("  " + line.strip())
        print()

    all_ok = print_specifications(read_measurements(log))
    print_operating_points(operating_point_rows(read_operating_points(log)))
    if args.plot:
        plot(out_dir, source.stem)
    return 0 if all_ok and not problems and result.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
