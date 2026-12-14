# -*- coding: utf-8 -*-
r"""EE 코드에서 주소 참조(lui+addiu/lw/sw…) 찾기 — python tools/eexref.py <주소hex> [...]"""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eedis import m
OPS = {9, 35, 43, 55, 63, 32, 36, 40, 41, 33, 37, 49, 57, 13}


def xref(targets, lo=0x100000, hi=0x41dec0):
    want = set(targets); out = []
    for a in range(lo, hi, 4):
        v = struct.unpack_from('<I', m, a)[0]
        if v >> 26 != 15: continue
        rt = (v >> 16) & 31; hi16 = v & 0xffff
        for b in range(a + 4, a + 200, 4):
            w = struct.unpack_from('<I', m, b)[0]
            if (w >> 21) & 31 == rt and (w >> 26) in OPS:
                lo16 = w & 0xffff
                t = (hi16 << 16) + (lo16 if (w >> 26) == 13 else (lo16 - 0x10000 if lo16 & 0x8000 else lo16))
                t &= 0xffffffff
                if t in want: out.append((t, a, b))
                break
            if (w >> 16) & 31 == rt and (w >> 26) in (15, 9, 35) and b != a: break
    return out


if __name__ == '__main__':
    for t, a, b in xref([int(x, 16) for x in sys.argv[1:]]): print('%08x  lui@%08x  use@%08x' % (t, a, b))
