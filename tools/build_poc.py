# -*- coding: utf-8 -*-
r"""PoC 빌드 (2026-12-13) — 바이블 몇 줄 한글 + UI 폰트에 한글 글리프 → P3DZ(날바이트) → ART.RCF 끝에 덧붙임 → ISO 늘림.

  바이블: GC tools/biblebuild.py(E 슬롯, blen 그대로) + data/poc_ui.tsv(색인=한국어, 색인·키는 GC 와 같음 — docs §4)
  폰트  : GC tools/kfont.py(--only 번역 글자) + p3dinject.py — frontend.p3d·ingame.p3d 의 폰트 «전부»(bootup·backend 는 안 건드림)
  RCF   : 바뀐 파일을 원본 RCF 끝(0x800 정렬)에 덧붙이고 목차의 (오프셋, 크기)만 고침 — 해시·이름표·순서 그대로.
  ISO   : 원본 복사본에서 ART.RCF(마지막 파일) 크기·볼륨 크기·UDF 파티션 길이·끝 AVDP 고침(tools/isofs.grow).

  python tools/build_poc.py [출력 ISO]   (기본 work/out/<원본 이름>)
"""
import os, shutil, struct, subprocess, sys, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rcf, p3dz, isofs
sys.stdout.reconfigure(encoding='utf-8')
GC = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'tools')
J = lambda *a: os.path.join(ROOT, *a)
NAME = 'Simpsons, The - Hit & Run (USA).iso'
PY = [sys.executable, '-W', 'ignore']
ENV = dict(os.environ, PYTHONIOENCODING='utf-8')
SCROOBY = 'art\\frontend\\scrooby\\'
FONT_FILES = ['frontend', 'ingame', 'bootup']   # PoC 2차: bootup 폰트(수락 □□ — 런타임 바인딩 의심) 직접


def run(*a):
    r = subprocess.run(PY + list(a), capture_output=True, text=True, encoding='utf-8', env=ENV)
    if r.returncode: sys.exit('⛔ %s\n%s%s' % (' '.join(a), r.stdout, r.stderr))
    return r.stdout


def fonts_in(p):
    out = []
    for l in run(os.path.join(GC, 'p3dfont.py'), p).splitlines():
        s = l.strip().split()
        if s and not l.startswith('#') and len(s) > 2 and s[1] == '크기': out.append(s[0])
    return out


def build_files():
    raw = J('work', 'raw'); tmp = J('work', 'poc'); os.makedirs(tmp, exist_ok=True)
    tsv = J('data', 'poc_ui.tsv')
    chars = ''.join(sorted({c for l in open(tsv, encoding='utf-8') if not l.startswith('#') and '\t' in l
                            for c in l.rstrip('\n').split('\t', 1)[1] if '가' <= c <= '힣'}))
    print('한글 글자', len(chars), chars)
    out = {}
    run(os.path.join(GC, 'biblebuild.py'), os.path.join(raw, 'srr2.p3d'), os.path.join(tmp, 'srr2.p3d'), tsv)
    out[SCROOBY + 'resource\\txtbible\\srr2.p3d'] = os.path.join(tmp, 'srr2.p3d')
    for fn in FONT_FILES:
        cur = os.path.join(raw, fn + '.p3d')
        for ft in fonts_in(cur):
            pre = os.path.join(tmp, 'f_%s_%s' % (fn, ft))
            for aw, ah in ((256, 256), (256, 512), (512, 512)):          # 넘치면 키움(큰 글꼴 boulder_24)
                r = subprocess.run(PY + [os.path.join(GC, 'kfont.py'), cur, '--font', ft, '--only', chars, '--atlas', str(aw),
                                         '--atlash', str(ah), '--out', pre], capture_output=True, text=True, encoding='utf-8', env=ENV)
                if r.returncode == 0: break
            else: sys.exit('⛔ %s %s 아틀라스 못 맞춤\n%s' % (fn, ft, r.stdout))
            nxt = os.path.join(tmp, '%s_%s.p3d' % (fn, ft))
            run(os.path.join(GC, 'p3dinject.py'), cur, nxt, '--font', ft, '--png', pre + '_%s_p0.png' % ft, '--glyphs', pre + '_%s.glyphs' % ft)
            cur = nxt; print('  %s.p3d %s 한글 글리프 넣음 (아틀라스 %dx%d)' % (fn, ft, aw, ah))
        out[SCROOBY + fn + '.p3d'] = cur
    # P3DZ 로 다시 싸기(날바이트) + 왕복 검사
    packed = {}
    for k, p in out.items():
        u = bytearray(open(p, 'rb').read())
        assert u[:4] == b'P3D\xff' and struct.unpack_from('<I', u, 4)[0] == 12, k
        struct.pack_into('<I', u, 8, len(u))      # 파일 머리 chunkSize = 파일 크기(p3dinject 가 안 고침 — GC 로딩 화면 크래시 교훈)
        u = bytes(u)
        from p3d_walk import check_tree; check_tree(u, k)
        z = p3dz.compress(u); assert p3dz.decompress(z) == u
        packed[k] = z
    return packed


def build_iso(packed, out_iso):
    D, base = rcf.directory('ART')
    src = rcf.ISO
    with open(src, 'rb') as f:
        fs = isofs.IsoFs(f); lba, size, _ = fs.iso['ART.RCF']
    assert lba * 2048 == base
    print('ISO 복사…'); shutil.copyfile(src, out_iso)
    with open(out_iso, 'r+b') as f:
        fs = isofs.IsoFs(f)
        # RCF 목차: 해시 순 표에서 해당 항목 찾아 (오프셋, 크기) 고침
        f.seek(base + 0x800); cnt = struct.unpack('<I', f.read(4))[0]
        f.seek(base + 0x810); tab = bytearray(f.read(12 * cnt))
        names = {nm.lower(): (hs, off, sz) for nm, hs, off, sz in D}
        end = (size + 0x7FF) & ~0x7FF
        for k, z in packed.items():
            hs, off, sz = names[k.lower()]
            idx = [i for i in range(cnt) if struct.unpack_from('<I', tab, 12 * i)[0] == hs]
            assert len(idx) == 1 and struct.unpack_from('<II', tab, 12 * idx[0] + 4) == (off, sz), k
            f.seek(base + end); f.write(z)
            struct.pack_into('<II', tab, 12 * idx[0] + 4, end, len(z))
            print('  %-50s %8d → %8d B @RCF+0x%X' % (k, sz, len(z), end))
            end = (end + len(z) + 0x7FF) & ~0x7FF
        f.seek(base + 0x810); f.write(tab)
        f.seek(base + end - 1); f.write(b'\0')                 # 마지막 파일 뒤 0x800 정렬까지 0
        new_size = end
        fs.set_file('ART.RCF', lba, new_size)
        sectors = lba + new_size // 2048 + 1
        f.seek(sectors * 2048 - 1); f.write(b'\0')
        f.truncate(sectors * 2048)
        fs.grow(sectors)
    # 되읽기: RCF 로 다시 꺼내 같은지
    D2, b2 = rcf.directory_mod('ART', out_iso)
    assert len(D2) == len(D) and sorted(e[1] for e in D2) == sorted(e[1] for e in D)
    for k, z in packed.items():
        assert rcf.read('ART', k, out_iso) == z, k
    with open(out_iso, 'rb') as f:
        fs = isofs.IsoFs(f); assert fs.iso['ART.RCF'][1] == new_size and fs.udf['ART.RCF'][1] == new_size
    h = hashlib.md5()
    with open(out_iso, 'rb') as f:
        for b in iter(lambda: f.read(1 << 24), b''): h.update(b)
    print('✅ %s · %d 섹터 · md5 %s' % (out_iso, sectors, h.hexdigest()))


if __name__ == '__main__':
    out_iso = sys.argv[1] if len(sys.argv) > 1 else J('work', 'out', NAME)
    os.makedirs(os.path.dirname(out_iso), exist_ok=True)
    build_iso(build_files(), out_iso)
