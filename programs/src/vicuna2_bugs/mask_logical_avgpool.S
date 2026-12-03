# RTL bug: mask_logical.S in its original context, muriscv_nn_avgpool_s8
# (driver: mask_logical_avgpool.c).
#
# tail(a0 = int32 sums[vl], a1 = vl, a2 = count, a3 = int8 out[vl]): the
# kernel's code after the summation loop, verbatim: round half away from
# zero, divide, clamp to int8, narrow, store.
#
# Expected (Mach-V): out[i] = (sums[i] + count/2) / count for sums[i] > 0,
# (sums[i] - count/2) / count otherwise, clamped to [-128, 127].
# RTL: vmnot.m sets only vl - 4 mask bits; the last 4 keep the vmsgt value.
# In the last 4 elements a positive sum gets + count/2 and then - count/2, a
# negative one neither: no rounding, so the result is off by one where the
# rounding matters (e.g. vl = 3, sum 119: 1 instead of 2).
.text
.globl tail
.type tail,@function
tail:
    li t1, -128                    # act_min
    li t2, 127                     # act_max
    srai t0, a2, 1                 # count / 2
    vsetvli zero,a1,e32,m8,ta,ma
    vle32.v v8,(a0)                # v8 = sums
    vs8r.v v8,(a0)                 # read v8: the load is done
    vmsgt.vi v0,v8,0               # mask = sums > 0 (vl bits; RTL: correct)
    vsetvli zero,zero,e32,m8,tu,ma
    vadd.vx v8,v8,t0,v0.t          # sums > 0:  += count / 2
    vsetvli zero,zero,e8,m2,ta,ma
    vmnot.m v0,v0                  # mask = sums <= 0 (RTL: only vl - 4 bits,
                                   # the last 4 stay as vmsgt wrote them)
    vsetvli zero,zero,e32,m8,tu,ma
    vsub.vx v8,v8,t0,v0.t          # sums <= 0: -= count / 2
    vsetvli zero,zero,e32,m8,ta,ma
    vdiv.vx v8,v8,a2               # / count (truncating)
    vmax.vx v8,v8,t1               # clamp
    vmin.vx v8,v8,t2
    vsetvli zero,zero,e16,m4,ta,ma
    vnclip.wi v16,v8,0             # narrow to int16, then int8 (no shift)
    vsetvli zero,zero,e8,m2,ta,ma
    vnclip.wi v8,v16,0
    vse8.v v8,(a3)                 # out
    ret
