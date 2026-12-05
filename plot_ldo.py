#!/usr/bin/env python3
"""Plot LDO PSRR, loop-gain Bode, and load-step results from ngspice wrdata files.

    python3 plot_ldo.py
    python3 plot_ldo.py ngspice_out/ldo_tb_updated

Reads ac_1m.txt, ac_10m.txt, and tran.txt written by ldo_tb_ngspice.py.
Writes separate PNGs for the report (no CosmosScope needed).
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

matplotlib.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "axes.labelsize": 11,
    "axes.titlesize": 12,
    "legend.fontsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

HERE = Path(__file__).resolve().parent
LOADS = (("1m", "1 mA"), ("10m", "10 mA"))


def load_ac(path):
    freq, psrr, t_db, t_ph = np.loadtxt(path).T
    return freq, psrr, t_db, t_ph


def load_tran(path):
    time, vout, _gate = np.loadtxt(path).T
    return time, vout


def style(ax):
    ax.grid(True, which="both", alpha=0.3)
    ax.tick_params(labelsize=10)


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)
    return path


def plot_psrr(out_dir, stem):
    fig, ax = plt.subplots(figsize=(6.5, 4.0))
    for tag, label in LOADS:
        freq, psrr, _, _ = load_ac(out_dir / f"ac_{tag}.txt")
        ax.semilogx(freq, psrr, label=f"IL = {label}", lw=1.8)
    ax.set(xlabel="Frequency (Hz)", ylabel="PSRR (dB)",
           title="PSRR vs frequency", xlim=(1, 1e9))
    ax.axvline(1e3, color="gray", ls=":", lw=0.8)
    ax.axvline(1e6, color="gray", ls=":", lw=0.8)
    ax.legend()
    style(ax)
    return save(fig, out_dir / f"{stem}_psrr.png")


def plot_bode(out_dir, stem):
    fig, (ax_m, ax_p) = plt.subplots(2, 1, figsize=(6.5, 6.0), sharex=True)
    for tag, label in LOADS:
        freq, _, t_db, t_ph = load_ac(out_dir / f"ac_{tag}.txt")
        ax_m.semilogx(freq, t_db, label=f"IL = {label}", lw=1.8)
        ax_p.semilogx(freq, t_ph, label=f"IL = {label}", lw=1.8)
    ax_m.axhline(0, color="gray", lw=0.8)
    ax_p.axhline(-180, color="gray", lw=0.8)
    ax_m.set(ylabel="|T| (dB)", title="Loop-gain Bode plot", xlim=(1, 1e9))
    ax_p.set(xlabel="Frequency (Hz)", ylabel="Phase (deg)")
    ax_m.legend()
    ax_p.legend()
    style(ax_m)
    style(ax_p)
    return save(fig, out_dir / f"{stem}_bode.png")


def plot_tran(out_dir, stem):
    time, vout = load_tran(out_dir / "tran.txt")
    fig, ax = plt.subplots(figsize=(6.5, 4.0))
    ax.plot(time * 1e6, vout, lw=1.6, color="C0")
    ax.axvline(2, color="gray", ls=":", lw=0.8)
    ax.axvline(5, color="gray", ls=":", lw=0.8)
    ax.set(xlabel="Time (µs)", ylabel="VOUT (V)",
           title="Load step: 1 mA → 10 mA → 1 mA", xlim=(0, 8))
    style(ax)
    return save(fig, out_dir / f"{stem}_tran.png")


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "ngspice_out" / "ldo_tb_updated"
    if not out_dir.is_absolute():
        out_dir = HERE / out_dir
    for name in ("ac_1m.txt", "ac_10m.txt", "tran.txt"):
        if not (out_dir / name).exists():
            sys.exit(f"Missing {out_dir / name}. Run: python3 ldo_tb_ngspice.py --plot")

    stem = out_dir.name
    paths = [plot_psrr(out_dir, stem), plot_bode(out_dir, stem), plot_tran(out_dir, stem)]
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
