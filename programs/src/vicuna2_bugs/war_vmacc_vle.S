# RTL bug: WAR hazard between the multiplier and the load unit (driver:
# war_vmacc_vle.c).
#
# h<k>(a0 = int32 val[32], a1 = int8 src[64], a2 = int32 out[32])
#
# Expected (RVV spec, Mach-V): out = val for every k. The vmacc reads its
# sources v0..v7 and v24..v31 as they are when it issues; a later write to
# v6/v7 must not change its result.
# RTL: for k = 1 (vle8.v v6) out[24..31] = val[24..31] * (packed src bytes as
# e32), e.g. out[24] = 25 * 0x04030201 = 1682649625: the load wrote v6/v7
# before the multiplier read them (no WAR check in the dispatcher).
# k = 0, 2, 3 are correct on the RTL too.
.text
.macro H name, kind
.globl \name
.type \name,@function
\name:
    li t0, 32
    vsetvli zero,t0,e32,m8,ta,ma   # vl = 32: 8 registers per group
    vle32.v v24,(a0)               # v24..v31 = val
    vmv.v.i v8,0                   # v8..v15  = 0
    vmv.v.i v0,1                   # v0..v7   = 1
    vs8r.v v24,(a2)                # read all three groups, so that their
    vs8r.v v8,(a2)                 # writes are done before the test
    vs8r.v v0,(a2)                 # sequence (out is overwritten below)
    vmacc.vv v8,v0,v24             # v8 += v0 * v24: should give v8 = val
.if \kind == 1                     # load into v6/v7, as the next iteration of
    vsetvli zero,t0,e8,m2,ta,ma    # the kernel's loop does: must not change
    vle8.v v6,(a1)                 # v8 (RTL: elements 24..31 change)
.elseif \kind == 2                 # ALU write to v6/v7: must not change v8
    vsetvli zero,t0,e8,m2,ta,ma    # (RTL: correct)
    vmv.v.i v6,7
.elseif \kind == 3                 # load into v2/v3 (elements 8..15 of the
    vsetvli zero,t0,e8,m2,ta,ma    # group, read early): must not change v8
    vle8.v v2,(a1)                 # (RTL: correct)
.endif
    vsetvli zero,t0,e32,m8,ta,ma
    vs8r.v v8,(a2)                 # out = v8, expected: val
    ret
.endm
H h0, 0                            # no write after the vmacc
H h1, 1                            # vle8.v v6   (fails on the RTL)
H h2, 2                            # vmv.v.i v6
H h3, 3                            # vle8.v v2
