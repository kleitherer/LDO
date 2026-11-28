* EE114 / EE214A device models for ngspice
* Port of ee114_hspice.sp Rev.1.2 (10/04/08, B. Murmann). The HSPICE file is left untouched.
* Developed and checked against ngspice-47. Re-check with: python3 verify_models.py
*
* USAGE
*   .include "ee114_ngspice.sp"
*   xmn1 d g s b nmos114 w=10u l=1u          (optionally m=4)
*   xmp1 d g s b pmos114 w=10u l=1u
*   xmn2 d g s b nmos114_ideal w=10u l=1u    (no lambda, no overlap / junction caps)
*
*   The MOSFETs are subcircuits, so the instance name starts with X, not M, and
*   both w and l must be given. Omitting one stops ngspice with
*   "Undefined parameter [w_is_required]" (or l_is_required) instead of silently
*   simulating a default size.
*   The transistor inside is called m0. Operating-point data for instance xmn1:
*     @m.xmn1.m0[id]  [gm]  [gds]  [gmbs]  [von]  [vdsat]  [cgs]  [cgd]  [cgb]  [cbd]  [cbs]
*   von is the threshold voltage including body effect (there is no [vth]). PMOS
*   values are reported sign-normalized (id, von, vdsat positive for a device that is on).
*   Inside a user subcircuit x1 the path becomes @m.x1.xmn1.m0[...].
*   Add  .save @m.xmn1.m0[gm]  (or "save" in .control) before the run to keep them
*   for swept analyses.
*
* WHY THE HSPICE FILE CANNOT BE INCLUDED DIRECTLY
*   ngspice level 1 does not know these HSPICE model parameters. It prints
*   "unrecognized parameter (...) - ignored" and carries on with a different device:
*
*   lmin/lmax/wmin/wmax   HSPICE picks nmos114.1 ... nmos114.21 by channel length, so
*                         "nmos114" resolves to the bin with lambda = 0.1u/L. ngspice
*                         only bins BSIM3/BSIM4/HiSIM models, so "nmos114" is not
*                         found, and naming a bin by hand (nmos114.1) applies that
*                         bin's lambda at any length.
*                         Here: lambda = {n_lambda/l} is evaluated per instance.
*   cox                   ngspice level 1 takes oxide capacitance only through tox.
*                         Without tox the Meyer gate capacitance is zero (cgs is
*                         then just the overlap term: 5 fF instead of 20.3 fF for
*                         10u/1u in saturation).
*                         Here: tox = eps_ox/cox = 15.01 nm, using ngspice's own
*                         eps_ox = 3.9 * 8.854214871e-12 F/m so Cox is exactly 2.3 mF/m^2.
*   acm=3 hdif cjgate=0   HSPICE derives the junction geometry from W and hdif.
*                         ngspice has no ACM for level 1 and defaults AD=AS=PD=PS=0,
*                         so cj/cjsw are accepted but give zero junction capacitance.
*                         Here: the ACM=3, GEO=0 values are passed explicitly:
*                           AD = AS = 2*hdif*W        (3u * W)
*                           PD = PS = 4*hdif + W      (6u + W; gate edge excluded,
*                                                      and cjgate=0 adds nothing for it)
*   capop=1               See "gate capacitance" below.
*
*   In addition, example_114.sp sweeps .param values (.dc ds ... gs ...) and uses
*   .option post / .probe i(mn1); ngspice .dc only sweeps sources, see example_ngspice.sp.
*
* WHAT IS IDENTICAL IN BOTH SIMULATORS (same equations, same parameter values)
*   Drain current   cutoff  vgs <= vth:      0   (no subthreshold conduction)
*                   triode  vds <  vgs-vth:  kp*(W/L)*(vgs-vth-vds/2)*vds*(1+lambda*vds)
*                   sat.    vds >= vgs-vth:  (kp/2)*(W/L)*(vgs-vth)^2*(1+lambda*vds)
*                   Leff = L and Weff = W (LD, WD, XL, XW are all zero in both).
*   Body effect     vth = vto + gamma*(sqrt(phi+vsb) - sqrt(phi)) for vsb >= 0,
*                   and sqrt(phi+vsb) is replaced by sqrt(phi) + vsb/(2*sqrt(phi)) for vsb < 0.
*   Overlap caps    Cgs,ov = cgso*W, Cgd,ov = cgdo*W, cgbo = 0.
*                   (The HSPICE file sets cgdo from n_cgso / p_cgso; that is kept here.
*                   The two values are equal, 0.5 nF/m.)
*   Junction caps   reverse bias: cj*AD/(1+Vr/pb)^mj + cjsw*PD/(1+Vr/pb)^mjsw
*   Junction diode  is = 1e-14 A per junction, n = 1 (default in both).
*
* WHERE THE TWO SIMULATORS DIFFER
*   Gate capacitance  HSPICE capop=1 is the "modified Meyer" model, ngspice level 1
*                     is the original Meyer model (HSPICE capop=0). Both give
*                     Cgs = 2/3*Cox*W*L in saturation, the same Cgs/Cgd expression
*                     in triode (1/2*Cox*W*L each at vds = 0) and Cgb = Cox*W*L in
*                     accumulation. HSPICE additionally blends between regions with
*                     built-in smoothing factors (weak inversion band vth..vth+0.1 V,
*                     low-vds band below 0.1 V) and uses a different Cgb expression
*                     in depletion and inversion. So in saturation HSPICE's intrinsic
*                     Cgd and Cgb are a smoothing factor times Cox*W*L, where
*                     ngspice gives exactly zero, and the curves differ near
*                     threshold and near vds = vdsat. The size of that residue is
*                     not given in the manual and was not measured.
*   Forward-biased    HSPICE extrapolates linearly from zero bias, C0*(1 + mj*V/pb),
*   junction caps     and ignores fc. ngspice follows the power law up to fc*pb =
*                     0.475 V and extrapolates linearly from there. Identical for
*                     reverse bias.
*   Temperature       HSPICE defaults to TEMP = TNOM = 25 C, ngspice to 27 C. The
*                     .options line below sets ngspice to 25 C so thermal voltage
*                     and thermal noise match (a .temp line in your deck still
*                     overrides it). At TEMP = TNOM the level 1 parameters are used
*                     as given in both simulators. Away from TNOM both apply
*                     SPICE-style scaling (kp as T^-1.5, vto and phi shifted), but the
*                     two implementations were not compared: treat temperature
*                     sweeps as unverified.
*   Channel lengths   HSPICE only accepts the lengths listed in ee114_hspice.sp
*                     (1u to 3u in 0.2u steps, 4u ... 10u in 1u steps, 13.8u, 20u,
*                     50u) and W >= 2u. This file accepts any w and l. Stay on the
*                     HSPICE list if the netlist must also run in HSPICE.
*   Shared diffusion  HSPICE GEO=1/2/3 and per-instance AD/AS/PD/PS are not
*                     supported by these subcircuits; every device is GEO=0.
*   Op-point caps     ngspice's [cgs] and [cgd] include the overlap capacitance,
*                     [cbd] and [cbs] are the junction capacitances. Check what the
*                     HSPICE .op listing includes before comparing numbers.
*
* Not compared against a real HSPICE run: the HSPICE side of the notes above is taken
* from the HSPICE MOSFET Models manual. In HSPICE, intrinsic gate capacitance is
* assumed active through cox (the HSPICE file calls the ideal models "no extrinsic
* capacitances", and passes cox and capop to them).

.options tnom=25 temp=25

*** NMOS DEVICE PARAMETERS (values copied from ee114_hspice.sp)
.param n_vto=0.5 n_cox=2.3m n_kp=50u n_gamma=0.6 n_phi=0.8 n_lambda=0.1u
.param n_cgdo=0.5n n_cgso=0.5n n_cj=0.1m n_cjsw=0.5n n_pb=0.95 n_mj=0.5 n_mjsw=0.33 n_hdif=1.5u

*** PMOS DEVICE PARAMETERS (values copied from ee114_hspice.sp)
.param p_vto=-0.5 p_cox=2.3m p_kp=25u p_gamma=0.6 p_phi=0.8 p_lambda=0.1u
.param p_cgdo=0.5n p_cgso=0.5n p_cj=0.3m p_cjsw=0.35n p_pb=0.95 p_mj=0.5 p_mjsw=0.33 p_hdif=1.5u

*** Oxide thickness that reproduces cox in ngspice (Cox = 3.9*8.854214871e-12/tox)
.param n_tox='3.9*8.854214871e-12/n_cox'
.param p_tox='3.9*8.854214871e-12/p_cox'

*** N-CHANNEL: lambda from channel length, junction geometry from hdif (HSPICE acm=3, GEO=0)
.subckt nmos114 d g s b w='w_is_required' l='l_is_required'
m0 d g s b nch w={w} l={l}
+ ad={2*n_hdif*w} as={2*n_hdif*w} pd={4*n_hdif+w} ps={4*n_hdif+w}
.model nch nmos level=1 vto={n_vto} kp={n_kp} gamma={n_gamma} phi={n_phi} lambda={n_lambda/l}
+ tox={n_tox} cgdo={n_cgso} cgso={n_cgso} cj={n_cj} cjsw={n_cjsw} pb={n_pb} mj={n_mj} mjsw={n_mjsw}
.ends nmos114

*** P-CHANNEL: lambda from channel length, junction geometry from hdif (HSPICE acm=3, GEO=0)
.subckt pmos114 d g s b w='w_is_required' l='l_is_required'
m0 d g s b pch w={w} l={l}
+ ad={2*p_hdif*w} as={2*p_hdif*w} pd={4*p_hdif+w} ps={4*p_hdif+w}
.model pch pmos level=1 vto={p_vto} kp={p_kp} gamma={p_gamma} phi={p_phi} lambda={p_lambda/l}
+ tox={p_tox} cgdo={p_cgso} cgso={p_cgso} cj={p_cj} cjsw={p_cjsw} pb={p_pb} mj={p_mj} mjsw={p_mjsw}
.ends pmos114

*** IDEALIZED N-CHANNEL: no channel length modulation, no extrinsic capacitances
.subckt nmos114_ideal d g s b w='w_is_required' l='l_is_required'
m0 d g s b nch w={w} l={l}
.model nch nmos level=1 vto={n_vto} kp={n_kp} gamma={n_gamma} phi={n_phi} tox={n_tox}
.ends nmos114_ideal

*** IDEALIZED P-CHANNEL: no channel length modulation, no extrinsic capacitances
.subckt pmos114_ideal d g s b w='w_is_required' l='l_is_required'
m0 d g s b pch w={w} l={l}
.model pch pmos level=1 vto={p_vto} kp={p_kp} gamma={p_gamma} phi={p_phi} tox={p_tox}
.ends pmos114_ideal

*** BJTS (elementary devices with Is=1fA; use m=... for other sizes)
*** Carried over for completeness: HSPICE "va" is written as vaf. Not verified beyond parsing.
.model npn npn is=1f bf=100 vaf=100 tf=20p
.model pnp pnp is=1f bf=50  vaf=50  tf=80p

*** Well-to-substrate diode (for PMOS), example for 10um*10um = 100pm^2:
*    (anode)  (cathode) (model) (area)
* d1 sub_node well_node  dwell   area=100p
*** ngspice-47 rejects HSPICE's positional area ("dwell 100p"): write area=100p.
*** vj=0.8 is HSPICE's default junction potential (ngspice would default to 1.0).
*** Carried over for completeness. Not verified beyond parsing.
.model dwell d cjo=1e-4 m=0.5 vj=0.8
