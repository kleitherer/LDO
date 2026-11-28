* EE114 simulation example
* MOSFET I-V curves
* B. Murmann, Fall 2008

* ee114 device models
.include "ee114_hspice.sp"

.param gs=1 ds=1

mn1 dn gn 0 0 nmos114 w=10u l=1u
mp1 dp gp 0 0 pmos114 w=10u l=1u

vgn gn 0 'gs'
vdn dn 0 'ds'
vgp gp 0 '-gs'
vdp dp 0 '-ds'

.op
.dc ds 0 5 0.01 gs 0.25 5 0.5
.option post brief nomod
.probe i(mn1) i(mp1)

.end
