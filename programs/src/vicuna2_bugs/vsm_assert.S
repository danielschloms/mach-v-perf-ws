# RTL bug: a mask store vsm.v aborts the RTL (driver: vsm_assert.c).
#
# vsm_assert(a0 = int32 s[vl], a1 = vl, a2 = add, a3 = scratch)
#
# Expected (RVV spec, Mach-V): scratch[0..] = the mask bits (s > 0), and
# s[i] += add where s[i] > 0.
# RTL: the vsm.v aborts the simulation with the assertion fifo_v3
# empty_read (pulp_common_cells/src/fifo_v3.sv:149). Without the vsm.v the
# sequence is correct.
.text
.globl vsm_assert
.type vsm_assert,@function
vsm_assert:
    vsetvli zero,a1,e32,m8,ta,ma
    vle32.v v8,(a0)                # v8 = s
    vs8r.v v8,(a3)                 # read v8: the load is done
    vmsgt.vi v0,v8,0               # mask = s > 0
    vsetvli zero,zero,e8,m2,ta,ma  # (as the kernel's vtype for mask ops)
    vsm.v v0,(a3)                  # store the mask (RTL: assertion, abort)
    vsetvli zero,zero,e32,m8,tu,ma
    vadd.vx v8,v8,a2,v0.t          # s > 0: += add
    vsetvli zero,zero,e32,m8,ta,ma
    vse32.v v8,(a0)                # s
    ret
