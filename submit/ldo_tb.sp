* EE114/214A Final Project: LDO regulator testbench

.option post=2 nomod accurate
.temp 27
.inc '/afs/ir.stanford.edu/class/ee114/hspice/ee114_hspice.sp'


**********************************************************************
* TODO: Enter your LDO design here
**********************************************************************

* Design in this file
*   Pass transistor   Mpass, PMOS, W = 269 um, L = 1 um (gate area 269 um^2)
*   OTA               folded cascode with NMOS input pair, 25 uA tail current,
*                     22 uA in each top PMOS source
*   Compensation      cascode compensation: Ccn from VOUT to x2 (source of M8) and
*                     Ccp from VOUT to f2 (source of M6). No Rz.
*   Bias bypass       Cbn from vcn to ground and Cbp from vcp to ground. They hold the
*                     cascode gates still during a load step, and Cbp keeps vcp (and
*                     so f2 and Ccp) from following ripple on VIN.
*   PSRR trim         Cff from VIN to x2 and Cf1 from f1 to ground. Small capacitors
*                     that cancel most of the remaining supply ripple at the gate of
*                     Mpass between 10 kHz and 1 MHz.
*   Overshoot         Ctl from VOUT to the tail node.
*   Added capacitance 30.0 pF in total (limit 50 pF). No capacitor from VOUT to
*                     ground or to VIN.
*   Supply current    73.0 uA at IL = 0 by hand calculation: 2 x 22 uA in the OTA,
*                     10 uA reference, 1.5 + 0.5 + 0.5 uA bias branches,
*                     16.5 uA in R1 + R2

* Pass transistor
.param wpass=269u lpass=1u
* Cascode compensation
.param ccn=8.75p ccp=2.15p
* Bias bypass
.param cbn=5p cbp=12.25p
* PSRR trim and overshoot
.param cff=0.45p cf1=0.55p ctl=0.85p

* OTA: folded cascode, NMOS input pair. Sizes from folded_cascode.py with
* I_T = 25 uA and I_B = 22 uA. Design values (current, Vov):
*   MB0       NMOS diode for the 10 uA reference -> vbn        10 uA   0.21 V
*   MB1, MB2  NMOS sink + PMOS diode             -> vb2       1.5 uA   0.21 V, 0.30 V
*   MB3, MB4  NMOS sink + PMOS diode             -> vcp       0.5 uA   0.21 V, 0.98 V
*   MB5, MB6  PMOS source + NMOS diode           -> vcn       0.5 uA   0.30 V, 0.69 V
*   M0        tail source                                      25 uA   0.21 V
*   M1, M2    input pair (M1 gate = inp, M2 gate = inn)      12.5 uA   0.21 V
*   M3, M4    top PMOS current sources                         22 uA   0.30 V
*   M5, M6    PMOS cascodes                                   9.5 uA   0.21 V
*   M7, M8    NMOS cascodes                                   9.5 uA   0.23 V
*   M9, M10   NMOS mirror, gates on node a                    9.5 uA   0.25 V
*   Output = drains of M6 and M8.
*   f2, x2 (sources of M6 and M8) and tail are pins for the capacitors in the ldo.
.subckt ota inp inn out vdd gnd f2 x2 tail
Iref vdd vbn 10u
MB0  vbn  vbn  gnd  gnd  nmos114 w=8.47u l=1u
MB1  vb2  vbn  gnd  gnd  nmos114 w=2.25u l=2u
MB2  vb2  vb2  vdd  vdd  pmos114 w=3.90u l=3u
MB3  vcp  vbn  gnd  gnd  nmos114 w=2.12u l=5u
MB4  vcp  vcp  vdd  vdd  pmos114 w=2.06u l=50u
MB5  vcn  vb2  vdd  vdd  pmos114 w=2.06u l=5u
MB6  vcn  vcn  gnd  gnd  nmos114 w=2.12u l=50u
M0   tail vbn  gnd  gnd  nmos114 w=21.13u l=1u
M1   f1   inp  tail gnd  nmos114 w=30.31u l=3u
M2   f2   inn  tail gnd  nmos114 w=30.31u l=3u
M3   f1   vb2  vdd  vdd  pmos114 w=57.52u l=3u
M4   f2   vb2  vdd  vdd  pmos114 w=57.52u l=3u
M5   a    vcp  f1   vdd  pmos114 w=35.90u l=2.4u
M6   out  vcp  f2   vdd  pmos114 w=35.90u l=2.4u
M7   a    vcn  x1   gnd  nmos114 w=21.27u l=3u
M8   out  vcn  x2   gnd  nmos114 w=21.27u l=3u
M9   x1   a    gnd  gnd  nmos114 w=18.03u l=3u
M10  x2   a    gnd  gnd  nmos114 w=18.03u l=3u
Cbn  vcn  gnd  'cbn'
Cbp  vcp  gnd  'cbp'
Cf1  f1   gnd  'cf1'
.ends ota

* Top-level LDO
* Note: The OTA output node must stay named "gate" 
.subckt ldo vin vref vfb vout gnd
Xota  vfb vref gate vin gnd f2 x2 tail ota
Mpass vout gate vin vin pmos114 w='wpass' l='lpass'
Ccn   vout x2   'ccn'
Ccp   vout f2   'ccp'
Cff   vin  x2   'cff'
Ctl   vout tail 'ctl'
.ends ldo


**********************************************************************
* Please do not edit below this line.
**********************************************************************
.param vin_dc=5 vref_dc=1.65 cl=10p rtop=100k rbot=100k
.param il_ac=1m

* PSRR
Vin_p   vin_p  0 dc 'vin_dc' ac 1
Vref_p  vref_p 0 dc 'vref_dc'
Xp      vin_p vref_p fb_p vout_p 0 ldo
Rtop_p  vout_p fb_p 'rtop'
Rbot_p  fb_p   0    'rbot'
Cl_p    vout_p 0    'cl'
Il_p    vout_p 0    dc 'il_ac'

* Loop gain
Vin_l   vin_l  0 dc 'vin_dc'
Vref_l  vref_l 0 dc 'vref_dc'
Xl      vin_l vref_l fb_l vout_l 0 ldo
Rbrk    vout_l lp_l 1g
Cbrk    lp_l   0    1
Vinj    inj    0    dc 0 ac 1
Esense  sense_l inj lp_l 0 1
Rtop_l  sense_l fb_l 'rtop'
Rbot_l  fb_l   0    'rbot'
Cl_l    vout_l 0    'cl'
Il_l    vout_l 0    dc 'il_ac'
Et      t_l    0    0 vout_l 1

* No-load quiescent current (independent of the swept/stepped load)
* Keep the feedback divider connected so its current is included in IQ.
Vin_q   vin_q  0 dc 'vin_dc'
Vref_q  vref_q 0 dc 'vref_dc'
Xq      vin_q vref_q fb_q vout_q 0 ldo
Rtop_q  vout_q fb_q 'rtop'
Rbot_q  fb_q   0    'rbot'
Cl_q    vout_q 0    'cl'
Il_q    vout_q 0    dc 0

* DC load sweep and load step
Vin_t   vin_t  0 dc 'vin_dc'
Vref_t  vref_t 0 dc 'vref_dc'
Xt      vin_t vref_t fb_t vout_t 0 ldo
Rtop_t  vout_t fb_t 'rtop'
Rbot_t  fb_t   0    'rbot'
Cl_t    vout_t 0    'cl'
Il_t    vout_t 0    dc 1m pulse(1m 10m 2u 12.5n 12.5n 3u 8u)


**********************************************************************
* Analyses
**********************************************************************
.op
.dc   Il_t 0.5m 10.5m 0.1m
.ac   dec 100 1 1g sweep il_ac 1m 10m 9m
.tran 0.5n 8u


**********************************************************************
* Measurements
**********************************************************************
* DC
.measure dc vout_1m   find v(vout_t) at=1m
.measure dc vout_10m  find v(vout_t) at=10m
.measure dc load_reg  param='(vout_1m-vout_10m)/9m'
.measure dc iin_1m    find i(vin_t) at=1m
.measure dc iin_10m   find i(vin_t) at=10m
.measure dc iq_1m     param='-iin_1m-1m'
.measure dc iq_10m    param='-iin_10m-10m'
* IQ is the total current drawn from the 5 V supply at IL = 0 mA.
* The q instance stays at zero load throughout the existing Il_t sweep;
* AT=1m selects a sweep point, not the load current of the q instance.
.measure dc iin_0m    find i(vin_q) at=1m
.measure dc iq        param='-iin_0m'
* Use this iq in the project FoM term (IQ / 500u)^2 and IQ specification.
* iq_1m and iq_10m are retained for reference, not used for the FoM.
* Calculate the FoM separately using the project formula, as before.

* AC 
.measure ac g_1k      find vdb(vout_p) at=1k
.measure ac g_1meg    find vdb(vout_p) at=1meg
.measure ac psrr_1k   param='-g_1k'
.measure ac psrr_1meg param='-g_1meg'
.measure ac t0_db     find vdb(t_l) at=10
.measure ac f_ugf     when vdb(t_l)=0 cross=1
.measure ac ph_ugf    find vp(t_l) when vdb(t_l)=0 cross=1
.measure ac pm        param='180+ph_ugf'
.measure ac gate_db   find vdb(xl.gate) at=10
.measure ac fb_db     find vdb(fb_l) at=10
.measure ac aota_db   param='gate_db-fb_db'

* TRAN  
.measure tran vout_pre  avg v(vout_t) from=1.5u to=2u
.measure tran vmin      min v(vout_t) from=2u   to=5u
.measure tran vmax      max v(vout_t) from=5u   to=8u
.measure tran vout_post avg v(vout_t) from=7.5u to=8u
.measure tran dv_under  param='vout_pre-vmin'
.measure tran dv_over   param='vmax-vout_post'
.measure tran dv_tr     param='dv_under+dv_over'

.end
