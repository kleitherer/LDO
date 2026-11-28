* EE114/214A Final Project: LDO regulator testbench

.option post=2 nomod accurate
.temp 27
.inc '/afs/ir.stanford.edu/class/ee114/hspice/ee114_hspice.sp'


**********************************************************************
* TODO: Enter your LDO design here
**********************************************************************

* Placeholder values, can delete
.param a0=1000 ro_ota=1meg
.param wpass=4000u lpass=1u
.param cc=20p rz=1k

* OTA
* Replace this placeholder with your transistor-level OTA
.subckt ota inp inn out vdd gnd
Eamp x gnd inp inn 'a0'
Rout x out 'ro_ota'
.ends ota

* Top-level LDO
* Note: The OTA output node must stay named "gate" 
.subckt ldo vin vref vfb vout gnd
Xota vfb vref gate vin gnd ota
Mpass vout gate vin vin pmos114 w='wpass' l='lpass'
Rz gate cz 'rz'
Cc cz vout 'cc'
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
