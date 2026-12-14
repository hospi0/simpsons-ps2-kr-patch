# -*- coding: utf-8 -*-
r"""RTTI 이름 → __tf 함수 → 가상 함수 표(8 B 항목) 덤프 — python tools/eertti.py <맹글 이름> [항목 수]"""
import sys, struct, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eexref, eedis
m = eedis.m


def vtables(name):
    a = m.find(name.encode() + b'\0', 0x420000, 0x4b0000)
    if a < 0: return None, []
    out = []
    for t, lu, b in eexref.xref([a]):
        f = lu
        while not eedis.one(f).startswith('addiu $sp, $sp, -'): f -= 4
        out += [(f, y.start()) for y in re.finditer(re.escape(struct.pack('<I', f)), m) if y.start() % 4 == 0]
    return a, out


if __name__ == '__main__':
    a, vts = vtables(sys.argv[1]); n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    print('이름', hex(a) if a else None)
    for f, v in vts:
        print('__tf %x · 표 항목 %x (vptr = %x)' % (f, v, v))
        for e in range(v, v + 8 * n, 8):
            d, fn = struct.unpack_from('<2I', m, e - 4)
            print('   [%2d] %08x  delta %x' % ((e - v) // 8, struct.unpack_from('<I', m, e + 4)[0], struct.unpack_from('<I', m, e)[0] if False else d))
