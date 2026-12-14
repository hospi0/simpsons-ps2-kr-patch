# -*- coding: utf-8 -*-
r"""RCF(RADCORE CEMENT LIBRARY) 아카이브 — 심슨 히트 앤 런 PS2 (2026-12-13)

구조(PS2 = 작은 끝; GC 판 simpsons-kr-patch tools/ksub.py dialog_keys() 와 같은 규칙, 엔디안만 다름):
  0x00  "RADCORE CEMENT LIBRARY"  0x20 u16 버전(01 02 00 01)
  0x800 u32 개수 · 0x804 u32 이름표 오프셋 · 0x808 u32 ? · 0x80C u32 ?
  0x810 목차 (해시, 오프셋, 크기) × 개수 — «해시 오름차순»
  이름표 = 이름표 오프셋 + 8 부터 (u32 길이(NUL 포함) + 이름 + NUL + u32 ?) × 개수 — «오프셋 순»
  ⇒ 목차를 오프셋 순으로 정렬해 이름과 짝짓는다(해시 함수 몰라도 됨).

  python tools/rcf.py list ART [패턴]          # ISO 안 ART.RCF 목록
  python tools/rcf.py get ART <이름…> <출력폴더>  # 꺼내기(이름 = 목록에 나온 대로, 부분 일치 아님)
"""
import os, re, struct, sys
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
ISO = r'C:/claude/roms/ps2/Simpsons, The - Hit & Run (USA).iso'


def iso_file(name, iso=ISO):
    from isofs import IsoFs
    with open(iso, 'rb') as f:
        lba, size, _ = IsoFs(f).iso[name.upper() + '.RCF']
    return lba * 2048, size


def directory(arc, iso=ISO):
    """[(이름, 해시, 아카이브 안 오프셋, 크기)] (오프셋 순) · 아카이브 ISO 오프셋"""
    base, size = iso_file(arc, iso)
    f = open(iso, 'rb'); f.seek(base)
    h = f.read(0x800 + 16)
    assert h.startswith(b'RADCORE CEMENT LIBRARY'), h[:32]
    cnt, noff = struct.unpack_from('<II', h, 0x800)
    f.seek(base); h = f.read(noff + 8 + cnt * 300)
    ents = [struct.unpack_from('<III', h, 0x810 + 12 * i) for i in range(cnt)]
    assert all(ents[i][0] < ents[i + 1][0] for i in range(cnt - 1)), '목차가 해시 순이 아니다'
    byoff = sorted(ents, key=lambda e: e[1])
    assert struct.unpack_from('<I', h, noff)[0] == cnt
    q = noff + 8; out = []
    for k in range(cnt):
        ln = struct.unpack_from('<I', h, q)[0]
        nm = h[q + 4:q + 4 + ln].rstrip(b'\0').decode('latin1')
        q += 4 + ln + 4
        hs, off, sz = byoff[k]
        assert off + sz <= size, (nm, off, sz)
        out.append((nm, hs, off, sz))
    return out, base


def directory_mod(arc, iso):
    """고친 ISO 의 RCF — 덧붙이면 «이름표 = 오프셋 순»이 깨지므로 이름은 원본의 해시→이름으로 붙인다(게임은 해시 표로 찾음)."""
    if iso == ISO: return directory(arc, iso)
    D0, _ = directory(arc, ISO); hn = {hs: nm for nm, hs, off, sz in D0}
    base, size = iso_file(arc, iso)
    f = open(iso, 'rb'); f.seek(base + 0x800); cnt = struct.unpack('<I', f.read(4))[0]
    f.seek(base + 0x810); t = f.read(12 * cnt)
    out = []
    for i in range(cnt):
        hs, off, sz = struct.unpack_from('<III', t, 12 * i)
        assert off + sz <= size, (hn[hs], off, sz, size)
        out.append((hn[hs], hs, off, sz))
    return sorted(out, key=lambda e: e[2]), base


def read(arc, name, iso=ISO):
    D, base = directory_mod(arc, iso)
    for nm, hs, off, sz in D:
        if nm.lower() == name.lower():
            f = open(iso, 'rb'); f.seek(base + off); return f.read(sz)
    raise KeyError(name)


def main():
    cmd, arc = sys.argv[1], sys.argv[2]
    D, base = directory(arc)
    if cmd == 'list':
        pat = re.compile(sys.argv[3], re.I) if len(sys.argv) > 3 else None
        for nm, hs, off, sz in D:
            if not pat or pat.search(nm): print('%08X %10d %9d %s' % (hs, off, sz, nm))
        print('항목 %d' % len(D), file=sys.stderr)
    elif cmd == 'get':
        names, od = sys.argv[3:-1], sys.argv[-1]
        idx = {nm.lower(): (off, sz, nm) for nm, hs, off, sz in D}
        f = open(ISO, 'rb')
        for n in names:
            off, sz, nm = idx[n.lower()]
            f.seek(base + off); p = os.path.join(od, nm.replace('\\', '/'))
            os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
            open(p, 'wb').write(f.read(sz)); print(p, sz)


if __name__ == '__main__':
    main()
