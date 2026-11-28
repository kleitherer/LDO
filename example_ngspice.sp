* EE114 simulation example (ngspice port of example_114.sp)
* MOSFET I-V curves
* Run with: ngspice -b example_ngspice.sp

* ee114 device models
.include "ee114_ngspice.sp"

* MOSFETs are subcircuits in the ngspice model file: X prefix instead of M
xmn1 dn gn 0 0 nmos114 w=10u l=1u
xmp1 dp gp 0 0 pmos114 w=10u l=1u

* HSPICE swept .param gs / ds. ngspice .dc sweeps sources, so vgn and vdn are
* swept directly and the PMOS biases follow with opposite sign (vgp=-vgn, vdp=-vdn).
vgn gn 0 1
vdn dn 0 1
egp gp 0 gn 0 -1
edp dp 0 dn 0 -1

.control
* HSPICE: .op (at gs=1, ds=1). von is the threshold voltage including body effect.
op
print @m.xmn1.m0[id] @m.xmn1.m0[von] @m.xmn1.m0[vdsat] @m.xmn1.m0[gm] @m.xmn1.m0[gds] @m.xmn1.m0[gmbs]
print @m.xmp1.m0[id] @m.xmp1.m0[von] @m.xmp1.m0[vdsat] @m.xmp1.m0[gm] @m.xmp1.m0[gds] @m.xmp1.m0[gmbs]
print @m.xmn1.m0[cgs] @m.xmn1.m0[cgd] @m.xmn1.m0[cgb] @m.xmn1.m0[cbd] @m.xmn1.m0[cbs]
print @m.xmp1.m0[cgs] @m.xmp1.m0[cgd] @m.xmp1.m0[cgb] @m.xmp1.m0[cbd] @m.xmp1.m0[cbs]

* HSPICE: .dc ds 0 5 0.01 gs 0.25 5 0.5  with  .probe i(mn1) i(mp1)
* The device drain currents are saved, as .probe i(mn1) does in HSPICE. (Source
* branch currents such as i(vdn) are only accurate to reltol, 0.1% by default.)
save all @m.xmn1.m0[id] @m.xmp1.m0[id]
dc vdn 0 5 0.01 vgn 0.25 5 0.5
let id_n = @m.xmn1.m0[id]
let id_p = @m.xmp1.m0[id]

* Columns: vds  vgs  id_n  id_p   (PMOS: vds, vgs and id_p are magnitudes)
set numdgt=12
set wr_singlescale
set wr_vecnames
wrdata example_ngspice_dc.txt v(gn) id_n id_p
.endc

.end
