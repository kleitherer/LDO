* PMOS Pass Transistor Characterization
* EE214A LDO Final Project
* Run with: ngspice -b pass_transistor.sp > pass_transistor.lis

* ngspice models (HSPICE: .include 'ee114_hspice.sp', and M instead of X below)
.include "ee114_ngspice.sp"

* Same temperature as the project testbench (the models are specified at 25 C)
.temp 27

* Fixed terminal voltages
VDD s 0 DC 5
VG  g 0 DC 3.5

* Independent drain voltage sources
VD1 d1 0 DC 3.3
VD2 d2 0 DC 3.3
VD3 d3 0 DC 3.3

* 10th percentile: large transistor
XM1 d1 g s s pmos114 W=1247u L=1u

* 50th percentile: medium transistor
XM2 d2 g s s pmos114 W=502u L=1u

* 90th percentile: small transistor
XM3 d3 g s s pmos114 W=269u L=1u

.control
* Record drain current and gm of each device (HSPICE: .probe dc I(VD1) ...)
save all @m.xm1.m0[id] @m.xm2.m0[id] @m.xm3.m0[id]
+ @m.xm1.m0[gm] @m.xm2.m0[gm] @m.xm3.m0[gm]

* Sweep gate voltage
dc VG 2.5 4.5 0.001

let id1 = @m.xm1.m0[id]
let id2 = @m.xm2.m0[id]
let id3 = @m.xm3.m0[id]
let gm1 = @m.xm1.m0[gm]
let gm2 = @m.xm2.m0[gm]
let gm3 = @m.xm3.m0[gm]

* Extract required gate voltages at 10 mA
meas dc VG1_10m FIND V(g) WHEN id1=10m
meas dc VG2_10m FIND V(g) WHEN id2=10m
meas dc VG3_10m FIND V(g) WHEN id3=10m

* Extract required gate voltages at 1 mA
meas dc VG1_1m FIND V(g) WHEN id1=1m
meas dc VG2_1m FIND V(g) WHEN id2=1m
meas dc VG3_1m FIND V(g) WHEN id3=1m

* Transconductance at 10 mA and 1 mA
meas dc GM1_10m FIND gm1 WHEN id1=10m
meas dc GM2_10m FIND gm2 WHEN id2=10m
meas dc GM3_10m FIND gm3 WHEN id3=10m
meas dc GM1_1m FIND gm1 WHEN id1=1m
meas dc GM2_1m FIND gm2 WHEN id2=1m
meas dc GM3_1m FIND gm3 WHEN id3=1m

* Columns: VG  id1  id2  id3  gm1  gm2  gm3
set wr_singlescale
set wr_vecnames
wrdata pass_transistor_dc.txt id1 id2 id3 gm1 gm2 gm3
.endc

.end
