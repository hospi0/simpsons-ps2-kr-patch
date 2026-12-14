# -*- coding: utf-8 -*-
r"""UI p3d 안 글 요소(0x18007) → (폰트 실명, 바이블 키) — 폰트마다 «그 폰트가 그리는 한국어 글자» 집합 (2026-12-13)
  글 요소: 이름 … u8+폰트 작업명(font0_16 등) … 자식 0x1800B = u8+«srr2» u8+키 이름. 작업명→실명 = 0x18104(작업명, 경로, 실명).
  키 해시 = GC biblekeys.bible_hash: h = (h*64 + c) mod M, M = 바이블 언어 청크의 두 번째 u32(a).
  ⚠ 코드가 실행 중에 넣는 글(동적)은 여기 안 잡힘 — 요소에 적힌 «정적 키»만.
  python tools/fontuse.py <p3d> <번역 tsv>
"""
import os, re, struct, sys
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'tools'))
import txtbible


def bible_hash(name, mod):
    h = 0
    for ch in name.encode('latin1'):
        h = (h * 64 + (ch - 256 if ch > 127 else ch)) % mod
    return h


def pstr(d, p):
    n = d[p]; return d[p + 1:p + 1 + n].rstrip(b'\0').decode('latin1'), p + 1 + n


def elements(d):
    refs = {}; out = []

    def walk(a, b):
        p = a
        while p < b:
            cid, dsz, csz = struct.unpack_from('<III', d, p)
            if cid == 0x18104:
                w, q = pstr(d, p + 12); q += 4; _, q = pstr(d, q); q += 0
                m = re.search(rb'\x00([\x04-\x20])([A-Za-z0-9_]+)', d[q - 1:p + dsz])
                real = d[p + 12:p + dsz]
                nm = re.findall(rb'[A-Za-z0-9_]{6,}', real)
                refs[w] = nm[-1].decode()
            if cid == 0x18007:
                el, q = pstr(d, p + 12)
                fm = re.search(rb'(font\d_\d+)', d[p + 12:p + dsz]); font = fm.group(1).decode() if fm else None
                keys = []
                k = p + dsz
                while k < p + csz:
                    c2, d2, s2 = struct.unpack_from('<III', d, k)
                    if c2 == 0x1800B:
                        _, r = pstr(d, k + 12); key, _ = pstr(d, r); keys.append(key)
                    k += s2
                out.append((el, font, keys))
            if csz > dsz: walk(p + dsz, p + csz)
            p += csz
    walk(12, len(d))
    return out, refs


def main():
    d = open(sys.argv[1], 'rb').read()
    tsv = sys.argv[2]
    B = open(os.path.join(ROOT, 'work', 'raw', 'srr2.p3d'), 'rb').read()
    L = [x for x in txtbible.langs(B) if x['code'] == 'E'][0]
    idx = {k: i for i, k in enumerate(L['keys'])}
    ko = {}
    for l in open(tsv, encoding='utf-8'):
        if '\t' in l and not l.startswith('#'):
            i, v = l.rstrip('\n').split('\t', 1); ko[int(i)] = v
    els, refs = elements(d)
    print('폰트 참조', refs)
    use = {}; miss = 0
    for el, font, keys in els:
        for key in keys:
            h = bible_hash(key, L['a'])
            if h not in idx: miss += 1; continue
            i = idx[h]
            use.setdefault(refs.get(font, font), set()).update(c for c in ko.get(i, '') if '\uac00' <= c <= '\ud7a3')
    print('글 요소 %d · 키 못 찾음 %d' % (len(els), miss))
    for f, s in sorted(use.items(), key=lambda x: -len(x[1])): print('%-12s 한글 %3d자' % (f, len(s)))


if __name__ == '__main__':
    main()
