# -*- coding: utf-8 -*-
r"""P3DZ(압축 Pure3D) 풀기·싸기 — 심슨 히트 앤 런 PS2 (2026-12-13)

파일: "P3DZ" · u32 풀린 전체 크기 · { u32 압축 크기 · u32 풀린 크기(≤0x1000) · 압축 바이트 } 반복.
블록 부호(LZ, 가설 → 풀린 결과로 검산: «P3D\xFF» 머리·파일 크기 칸·청크 트리·전체 크기):
  c = 다음 바이트
  c < 16  : 날바이트 run = c (0 이면 15 + 이어지는 바이트들, 0 마다 +255) → run 바이트 복사
  c ≥ 16  : 일치 길이 = c & 15 (0 이면 15 + 같은 방식), 거리 = (c >> 4) | 다음바이트 << 4 → 출력에서 거리만큼 뒤부터 복사(겹침 허용)

  python tools/p3dz.py d <입력> <출력>     # 풀기
  python tools/p3dz.py c <입력> <출력>     # 싸기(탐욕 LZ — 원본과 비슷한 크기, 블록마다 풀어 검산)
  python tools/p3dz.py check <입력>        # 풀고 → 다시 싸서 → 풀어 같은지
"""
import struct, sys


def ext_len(src, i, base):
    n = base
    if n == 0:
        n = 15
        while src[i] == 0:
            n += 255; i += 1
        n += src[i]; i += 1
    return n, i


def block(src, out_len):
    out = bytearray(); i = 0
    while len(out) < out_len:
        c = src[i]; i += 1
        if c < 16:
            n, i = ext_len(src, i, c)
            out += src[i:i + n]; i += n
        else:
            n, i = ext_len(src, i, c & 15)
            dist = (c >> 4) | (src[i] << 4); i += 1
            p = len(out) - dist
            assert p >= 0, ('거리 넘침', dist, len(out))
            for k in range(n): out.append(out[p + k])
    assert len(out) == out_len and i == len(src), (len(out), out_len, i, len(src))
    return bytes(out)


def decompress(d):
    assert d[:4] == b'P3DZ', d[:4]
    total = struct.unpack_from('<I', d, 4)[0]
    out = bytearray(); p = 8
    while len(out) < total:
        cs, us = struct.unpack_from('<II', d, p); p += 8
        out += block(d[p:p + cs], us); p += cs
    assert len(out) == total and p == len(d), (len(out), total, p, len(d))
    return bytes(out)


def lit_run(chunk):
    """날바이트만으로 블록 부호화"""
    o = bytearray(); n = len(chunk)
    if n < 16 and n > 0:
        o.append(n)
    else:
        o.append(0); r = n - 15
        while r > 255: o.append(0); r -= 255
        o.append(r)
    return bytes(o) + chunk


def compress_raw(d):
    out = bytearray(b'P3DZ' + struct.pack('<I', len(d)))
    for k in range(0, len(d), 0x1000):
        ch = d[k:k + 0x1000]; b = lit_run(ch)
        out += struct.pack('<II', len(b), len(ch)) + b
    return bytes(out)


def ext_bytes(n):
    """길이 n(>15)을 «0 + 확장»으로: 15 를 빼고 255 마다 0, 마지막 바이트(1~255)"""
    o = bytearray(); r = n - 15
    while r > 255: o.append(0); r -= 255
    o.append(r); return bytes(o)


def comp_block(b):
    """탐욕 LZ — 거리 1~4095 중 «아래 4비트 ≠ 0»(c ≥ 16 이어야 일치로 읽힘), 길이 ≥ 5"""
    from collections import defaultdict
    out = bytearray(); lit = bytearray(); i = 0; n = len(b); idx = defaultdict(list)

    def flush():
        if lit:
            if len(lit) < 16: out.append(len(lit))
            else: out.append(0); out.extend(ext_bytes(len(lit)))
            out.extend(lit); lit.clear()
    while i < n:
        best_l = 0; best_d = 0
        if i + 3 <= n:
            for j in reversed(idx.get(b[i:i + 3], ())[-64:]):
                d = i - j
                if d > 4095: break
                if d & 15 == 0: continue
                l = 0
                while i + l < n and b[j + l] == b[i + l]: l += 1
                if l > best_l: best_l, best_d = l, d
        if best_l >= 5:                          # 원본 압축은 길이 5 이상만 씀(실측) — 검증된 부호 범위 안에서
            flush()
            if best_l < 16: out.append(((best_d & 15) << 4) | best_l)
            else: out.append((best_d & 15) << 4); out.extend(ext_bytes(best_l))
            out.append(best_d >> 4)
            for k in range(i, min(i + best_l, n - 2)): idx[b[k:k + 3]].append(k)
            i += best_l
        else:
            if i + 3 <= n: idx[b[i:i + 3]].append(i)
            lit.append(b[i]); i += 1
    flush()
    return bytes(out)


def compress(d):
    out = bytearray(b'P3DZ' + struct.pack('<I', len(d)))
    for k in range(0, len(d), 0x1000):
        ch = d[k:k + 0x1000]; b = comp_block(ch)
        assert block(b, len(ch)) == ch
        out += struct.pack('<II', len(b), len(ch)) + b
    return bytes(out)


if __name__ == '__main__':
    cmd = sys.argv[1]; d = open(sys.argv[2], 'rb').read()
    if cmd == 'd':
        u = decompress(d); open(sys.argv[3], 'wb').write(u)
        print('풀림 %d → %d B · 머리 %s · 파일 크기 칸 %d' % (len(d), len(u), u[:4], struct.unpack_from('<I', u, 8)[0]))
    elif cmd == 'c':
        c = compress(d); open(sys.argv[3], 'wb').write(c); print('쌈(LZ) %d → %d B' % (len(d), len(c)))
    elif cmd == 'check':
        u = decompress(d); assert decompress(compress_raw(u)) == u; print('왕복 같음', len(u))
