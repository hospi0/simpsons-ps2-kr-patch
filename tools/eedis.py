# -*- coding: utf-8 -*-
r"""EE(R5900) 낱말 단위 디스어셈블 — capstone MIPS64 + lq/sq/MMI 직접 풀이(capstone 은 이걸 MSA 로 잘못 읽음).
  메모리 = 원본 게임 중 스테이트(work/user_states/x_pause/eeMemory.bin, 코드 멀쩡)
  python tools/eedis.py dis <주소hex> [명령 수]"""
import struct, capstone, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = open(os.path.join(ROOT, 'work', 'user_states', 'x_pause', 'eeMemory.bin'), 'rb').read()
md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS64 | capstone.CS_MODE_LITTLE_ENDIAN)
R = ['zero','at','v0','v1','a0','a1','a2','a3','t0','t1','t2','t3','t4','t5','t6','t7','s0','s1','s2','s3','s4','s5','s6','s7','t8','t9','k0','k1','gp','sp','fp','ra']


def one(a):
    w = struct.unpack_from('<I', m, a)[0]; op = w >> 26
    rs, rt = R[(w >> 21) & 31], R[(w >> 16) & 31]; imm = w & 0xffff; simm = imm - 0x10000 if imm & 0x8000 else imm
    if op == 0x1e: return 'lq %s, %d(%s)' % (rt, simm, rs)
    if op == 0x1f: return 'sq %s, %d(%s)' % (rt, simm, rs)
    if op == 0x1c:
        f = w & 63; rd = R[(w >> 11) & 31]; sub = (w >> 6) & 31
        if f in (0x28, 0x29, 0x08, 0x09): return 'mmi%x.%x %s, %s, %s' % (f, sub, rd, rs, rt)
        if f == 0x18: return 'mult1 %s, %s, %s' % (rd, rs, rt)
        if f == 0x1a: return 'div1 %s, %s' % (rs, rt)
        if f in (0x10, 0x12): return ('mfhi1 ' if f == 0x10 else 'mflo1 ') + rd
        return 'mmi.%02x %08x' % (f, w)
    for i in md.disasm(m[a:a + 4], a): return '%s %s' % (i.mnemonic, i.op_str)
    return '.word %08x' % w


def dis(a, n):
    for k in range(n): print('%08x: %s' % (a + 4 * k, one(a + 4 * k)))


if __name__ == '__main__':
    if sys.argv[1] == 'dis': dis(int(sys.argv[2], 16), int(sys.argv[3]) if len(sys.argv) > 3 else 60)
