# RTL bug: mask-logical instructions write only vl - 4 mask bits (driver:
# mask_logical.c).
#
# n<k>(a0 = vl, a1 = uint8 mask_out[16]): v0 = 0, one mask-producing
# instruction with vl = a0 at e32/m8, then all of v0 stored.
#
# Expected (RVV spec, Mach-V): mask bits 0..vl-1 set for every k (the mask
# ops and the compare all produce vl bits).
# RTL: vmset.m and vmnot.m set bits 0..vl-5 only (vl = 6 -> 0x3 instead of
# 0x3f, vl = 1 -> 0); vmsgt.vi is correct. Independent of SEW/LMUL (also at
# e8/m1, e8/m2, e16/m2, e32/m1).
.text
.macro N name, kind
.globl \name
.type \name,@function
\name:
    vsetvli zero,a0,e32,m8,ta,ma
    vmv.v.i v8,1                   # v8.. = 1, for the compare (k = 2)
    vsetvli t0,zero,e8,m1,ta,ma
    vmv.v.i v0,0                   # all mask bits 0
    vs1r.v v0,(a1)                 # read v0: its write is done
    vsetvli zero,a0,e32,m8,ta,ma   # vl = a0
.if \kind == 0
    vmset.m v0                     # = vmxnor.mm v0,v0,v0: bits 0..vl-1 = 1
.elseif \kind == 1
    vmnot.m v0,v0                  # = vmnand.mm v0,v0,v0: bits 0..vl-1 = 1
.elseif \kind == 2
    vmsgt.vi v0,v8,0               # 1 > 0: bits 0..vl-1 = 1 (RTL: correct)
.endif
    vs1r.v v0,(a1)                 # mask_out = v0, expected (1 << vl) - 1
    ret
.endm
N n0, 0                            # vmset.m  (fails on the RTL)
N n1, 1                            # vmnot.m  (fails on the RTL)
N n2, 2                            # vmsgt.vi (reference)
