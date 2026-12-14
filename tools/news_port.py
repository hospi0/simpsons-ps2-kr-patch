# -*- coding: utf-8 -*-
r"""로딩 신문 7장 — GC v0.9 한글판 그림 이식 (2026-12-14, docs §21)

  PS2 loadingN.p3d = 0x19005 묶음 안 0x19001(+0x19002 PNG) 6조각(288×224). 조각 1~5 는 GC 원본과 «바이트까지 같다»,
  조각 6(32×32, 신문 바깥 여백)만 다름(GC 는 DXT1, PS2 는 PNG — GC 도 안 건드림).
  ⇒ 새 파일 = PS2 파일 머리·묶음 머리 + GC 한글판(work/news/p3d/kr_loadingN.p3d) 조각 1~5 + PS2 조각 6, 크기 필드 고침.
  python tools/news_port.py      → work/news/kr_loadingN.p3d + 검산
"""
import io, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
GCT = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'tools')
sys.path.insert(0, HERE); sys.path.insert(0, GCT)
GCKR = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'work', 'news', 'p3d', 'kr_loading%d.p3d')
GCORIG = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'work', 'news', 'p3d', 'loading%d.p3d')
NAME = 'art\\frontend\\dynaload\\images\\loading%d.p3d'


def children(u):
    """묶음(0x19005) 머리 바이트, 자식 0x19001 청크 바이트 목록"""
    cid, dsz, csz = struct.unpack_from('<III', u, 12)
    assert cid == 0x19005 and 12 + csz == len(u), '묶음 하나짜리 파일이 아님'
    head = u[12:12 + dsz]; p = 12 + dsz; kids = []
    while p < len(u):
        c, d, s = struct.unpack_from('<III', u, p)
        assert c == 0x19001; kids.append(u[p:p + s]); p += s
    return head, kids


def tiles(u):
    import p3d
    return [u[off + 16:off + 16 + struct.unpack_from('<I', u, off + 12)[0]] for _, cid, off, _, _ in p3d.walk(u, 12) if cid == 0x19002]


def port(ps2, gckr, gcorig):
    h, kp = children(ps2); _, kk = children(gckr); _, ko = children(gcorig)
    assert len(kp) == len(kk) == 6
    for a, b in zip(tiles(ps2)[:5], tiles(gcorig)[:5]):
        assert a == b, 'PS2 조각이 GC 원본과 다름 — 이식 불가'
    body = h + b''.join(kk[:5]) + kp[5]
    head = bytearray(ps2[:12]); hb = bytearray(body)
    struct.pack_into('<I', hb, 8, len(body))                  # 묶음 전체 크기
    struct.pack_into('<I', head, 8, 12 + len(body))           # 파일 머리 크기
    out = bytes(head) + bytes(hb)
    t = tiles(out)
    assert t[:5] == tiles(gckr)[:5] and t[5] == tiles(ps2)[5], '되읽기 불일치'
    from p3d_walk import check_tree; check_tree(out, 'news')
    return out


def build(raw_get, outdir):
    """raw_get(이름) → 풀린 PS2 p3d · 반환 {RCF 이름: 출력 경로}"""
    res = {}
    for i in range(1, 8):
        u = port(raw_get(NAME % i), open(GCKR % i, 'rb').read(), open(GCORIG % i, 'rb').read())
        p = os.path.join(outdir, 'kr_loading%d.p3d' % i); open(p, 'wb').write(u); res[NAME % i] = p
    return res


if __name__ == '__main__':
    import rcf, p3dz
    os.makedirs(os.path.join(ROOT, 'work', 'news'), exist_ok=True)
    r = build(lambda n: p3dz.decompress(rcf.read('ART', n)), os.path.join(ROOT, 'work', 'news'))
    for k, v in r.items(): print(k, os.path.getsize(v))
