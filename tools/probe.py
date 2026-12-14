# -*- coding: utf-8 -*-
r"""정찰 훅(2026-12-14, docs §18) — 누가 어떤 인수로 글자를 그리는지 RAM 고리 버퍼에 남긴다.

  훅 자리(함수 첫 두 명령 → j 케이브 / nop, 케이브 끝에서 원래 두 명령 실행 후 func+8 로 복귀)
    FONT  0x334d38  tTextureFont 칸[18](글자 루프 — DisplayText 유력)  a0=폰트 a1=문자열?
    FETXT 0x301dc8  FeText 그리기 본체 후보                              a0=FeText
  케이브 = .data 의 0 구간(0x441000~, 모든 스테이트 0·참조 없음, docs §17)
  버퍼   = 훅마다 [+0 호출 수] [+0x10 + 16×(n%64)] = ra, a0, a1, a2
  읽기   = python tools/probe.py read <eeMemory.bin>
"""
import struct, sys

CAVE = 0x441000
HOOKS = [  # (이름, 함수, 원래 첫 두 명령, 케이브, 버퍼)
    ('FONT', 0x334d38, 0x441000, 0x442000),
    ('FETXT', 0x301dc8, 0x441100, 0x442800),
]
T0, T1, T2, A0, A1, A2, RA = 12, 13, 14, 4, 5, 6, 31   # t4~t6 — ⛔ t0~t3 은 EABI 5~8번째 인수
lui = lambda rt, imm: 0x3C000000 | rt << 16 | (imm & 0xffff)
lw = lambda rt, off, rs: 0x8C000000 | rs << 21 | rt << 16 | (off & 0xffff)
sw = lambda rt, off, rs: 0xAC000000 | rs << 21 | rt << 16 | (off & 0xffff)
addiu = lambda rt, rs, imm: 0x24000000 | rs << 21 | rt << 16 | (imm & 0xffff)
andi = lambda rt, rs, imm: 0x30000000 | rs << 21 | rt << 16 | (imm & 0xffff)
sll = lambda rd, rt, sa: rt << 16 | rd << 11 | sa << 6
addu = lambda rd, rs, rt: rs << 21 | rt << 16 | rd << 11 | 0x21
j = lambda t: 0x08000000 | ((t >> 2) & 0x3ffffff)
NOP = 0


def hi(a): return (a + 0x8000) >> 16
def lo(a): return a & 0xffff


def cave_words(func, orig2, buf):
    """t4~t6 = 함수 입구에서 죽은 임시 레지스터 — a0~a3·t0~t3(EABI 인수)·ra 는 안 건드림"""
    return [lui(T0, hi(buf)), addiu(T0, T0, lo(buf)),
            lw(T1, 0, T0), andi(T2, T1, 63), sll(T2, T2, 4), addu(T2, T2, T0),
            sw(RA, 0x10, T2), sw(A0, 0x14, T2), sw(A1, 0x18, T2), sw(A2, 0x1c, T2),
            addiu(T1, T1, 1), sw(T1, 0, T0),
            orig2[0], orig2[1], j(func + 8), NOP]


def patches(elf):
    """ELF 바이트(원본) → [(파일 위치, 원래 바이트, 새 바이트)] — 원래 바이트는 빌더가 대조"""
    out = []
    for name, func, cave, buf in HOOKS:
        fo = func - 0xFF000
        orig = elf[fo:fo + 8]
        o2 = struct.unpack('<2I', orig)
        out.append((fo, orig, struct.pack('<2I', j(cave), NOP)))
        cw = struct.pack('<%dI' % 16, *cave_words(func, o2, buf))
        co = cave - 0xFF000
        assert elf[co:co + len(cw)] == b'\0' * len(cw), name
        out.append((co, bytes(len(cw)), cw))
    return out


def read(path):
    m = open(path, 'rb').read()
    for name, func, cave, buf in HOOKS:
        n = struct.unpack_from('<I', m, buf)[0]
        print('== %s 호출 %d' % (name, n))
        for k in range(min(n, 64)):
            i = (n - 1 - k) % 64
            ra, a0, a1, a2 = struct.unpack_from('<4I', m, buf + 0x10 + 16 * i)
            s = ''
            p = a1 & 0x1ffffff
            if 0x100000 < p < 0x2000000 and p % 2 == 0:
                raw = m[p:p + 80]; e = raw.find(b'\0\0')
                if e > 0: s = raw[:e + (e % 2)].decode('utf-16-le', 'replace')
            print('  ra %08x a0 %08x a1 %08x a2 %08x  %s' % (ra, a0, a1, a2, s[:40]))


if __name__ == '__main__':
    if sys.argv[1] == 'read': read(sys.argv[2])
