# -*- coding: utf-8 -*-
r"""빌드 (2026-12-13, PoC build_poc.py 에서) — 화면 글 전체 한글 + UI 폰트에 한글 글리프 → P3DZ(날바이트) → ART.RCF 끝에 덧붙임 → ISO 늘림.

  바이블: GC tools/biblebuild.py(E 슬롯, blen 그대로) + 번역 = GC work/ui_kr_boot_en6.tsv 위에 data/ui_ps2_ko.tsv 덮어씀(색인·키 GC 와 같음 — docs §4)
          부호 뒤 공백 지움(전 프로젝트 규칙) · 토큰($ ¥ \\) 개수 원문과 같은지 검사 · 한글이 폰트에 없으면 빌드 실패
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


def run(*a):
    r = subprocess.run(PY + list(a), capture_output=True, text=True, encoding='utf-8', env=ENV)
    if r.returncode: sys.exit('⛔ %s\n%s%s' % (' '.join(a), r.stdout, r.stderr))
    return r.stdout


ATLAS = [(256, 128, 1), (256, 256, 1), (256, 512, 1), (512, 256, 1), (512, 512, 1), (512, 512, 2), (512, 512, 3)]
PUNCT = ',.!?…~:;'
# 한글 렌더 크기(kfont --size) — 기본(칸 높이−4)이면 칸 13px 폰트의 한글이 8px 로 뭉개짐(12-14 실기 «미션 목표 너무 작음»).
#   잉크 실측(tools/glyph_heights.py): Tt2001m 대문자 9px → 한글 12px(1~12행, 안 잘림) · boulder_16 과 같은 1.3배.
PACK_RAW = False                   # ⛔ True(압축 없이)는 부팅 멈춤(시험 22) — 원래대로 P3DZ
TAIL_PAD = 512                     # ISO 끝에 덧붙이는 빈 섹터 수(1 MB)
KSIZE = {'Tt2001m__14': 13, 'swz721n_10': 12}
KEEP_EN = {67: 'Language 화면 — 부팅 맨 먼저(언어 선택) ⏳확인 전', 1582: '동전 — 숫자와 이어 붙음(GC 8비트 sprintf) ⏳PS2 확인 전'}


def merged_tsv(tmp):
    import re
    E = [l.split('\t', 1)[1] for l in open(J('work', 'bible_E_ps2.tsv'), encoding='utf-8').read().splitlines()]
    ko = {}
    for p in (os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'work', 'ui_kr_boot_en6.tsv'), J('data', 'ui_ps2_ko.tsv')):
        for l in open(p, encoding='utf-8'):
            l = l.rstrip('\n')
            if not l.strip() or l.lstrip().startswith('#'): continue
            k, v = l.split('\t', 1); ko[int(k)] = v
    for k in KEEP_EN: ko.pop(k, None)
    bad = []
    for i, v in sorted(ko.items()):
        v = re.sub('([%s]) +(?=\\S)' % re.escape(PUNCT), r'\1', v)      # 부호 뒤 공백 지움(전 프로젝트 규칙)
        for t in '$¥\\':
            if v.count(t) != E[i].count(t): bad.append((i, t, E[i][:50], v[:50]))
        ko[i] = v
    if bad: sys.exit('⛔ 토큰 개수 다름 %d\n%s' % (len(bad), '\n'.join(map(str, bad[:20]))))
    p = os.path.join(tmp, 'ui_merged.tsv')
    open(p, 'w', encoding='utf-8').write(''.join('%d\t%s\n' % kv for kv in sorted(ko.items())))
    print('번역 %d줄(GC + PS2 전용) · 영문 유지 %s' % (len(ko), sorted(KEEP_EN)))
    return p


def check_glyphs(p3d, font, text):
    """그 폰트에 계획한 글자가 다 들어갔는지 — 없으면 빌드 실패(인코딩 누락 = 빌드 에러)"""
    import re
    out = run(os.path.join(GC, 'p3dfont.py'), p3d, '--codes')
    for blk in re.split(r'\n  (?=\S)', out):
        m = re.match(r'(\S+)\s+크기', blk); cl = re.search(r'코드: (.*)', blk)
        if not (m and cl) or m.group(1) != font: continue
        codes = {int(t[2:], 16) if t.startswith('U+') else int(t) for t in cl.group(1).split()}
        miss = ''.join(sorted(c for c in set(text) if ord(c) not in codes))
        if miss: sys.exit('⛔ %s %s 에 없는 글자: %s' % (os.path.basename(p3d), font, miss))
        return
    sys.exit('⛔ %s 에서 폰트 %s 를 못 찾음' % (p3d, font))


def font_plan(tsv, allchars):
    """파일·폰트마다 넣을 한글(docs §9) — 실행 중 폰트는 «이름»으로 묶이고 상주 bootup 사본이 쓰임(PoC 1·2 실기),
    ingame 은 메모리가 빠듯해(전부 넣으면 게임 진입 크래시) bootup 에 없는 boulder_24 만 — 정적 요소 글 + 짧은 동적 글(≤14자)."""
    import fontuse, txtbible, ksub_ps2
    B = open(J('work', 'raw', 'srr2.p3d'), 'rb').read()
    L = [x for x in txtbible.langs(B) if x['code'] == 'E'][0]
    idx = {k: i for i, k in enumerate(L['keys'])}
    ko = {int(l.split('\t', 1)[0]): l.rstrip('\n').split('\t', 1)[1] for l in open(tsv, encoding='utf-8') if '\t' in l}
    H = lambda s: {c for c in s if '\uac00' <= c <= '\ud7a3'}
    static = {}                                   # (파일, 폰트) → 한글
    used = set()
    for f in ('bootup', 'frontend', 'ingame', 'backend', 'language', 'minigame'):
        els, refs = fontuse.elements(open(J('work', 'raw', f + '.p3d'), 'rb').read())
        for el, font, keys in els:
            for k in keys:
                i = idx[fontuse.bible_hash(k, L['a'])]; used.add(i)
                static.setdefault((f, refs.get(font, font)), set()).update(H(ko.get(i, '')))
    dyn_short = set().union(*[H(v) for i, v in ko.items() if i not in used and len(v) <= 14])
    srt = lambda x: ''.join(sorted(x))
    b24 = set().union(*[v for (f, ft), v in static.items() if ft == 'boulder_24']) | dyn_short
    plan = {
        'frontend': {ft: allchars for ft in fonts_in(J('work', 'raw', 'frontend.p3d'))},
        # 시험 3(docs §11): bootup = 자기 글 요소 글자만(상주 메모리 증가 줄임) · ingame = 원본(게임 쪽 변수 없앰)
        # 12-14 실기: 메뉴 화면(frontend 요소)도 상주 bootup 사본 폰트로 그림(타이틀 «스타트»·조작 설정 표시/진동/뒤로 □, bootup 에 있던 글자만 나옴)
        #   ⇒ bootup boulder_16·Tt2001m__14 = 한글 전부. 예전 «bootup +160 KB 크래시»는 HUD 힙 넘침이었음(docs §14).
        'bootup': {ft: allchars for ft in ('boulder_16', 'Tt2001m__14')},
        # 시험 4(docs §12): 게임 중 글은 ingame 자기 폰트로 그림(시험 3 실기 — 게임 중 전부 □) · 메모리 아껴 정적 글자 위주
        # backend(로딩 화면, 게임 진입 «로딩 중» □) — 예전 4b7a55ca «FILE NOT FOUND»는 backend 가 ISO 맨 끝 파일이었던 판뿐
        #   ⇒ 12-14: 맨 끝이 아닌 자리(ingame 앞)에 두고 ISO 끝에 1 MB 여백(TAIL_PAD) — 끝 넘어 읽기 의심
        'backend': {'boulder_16': srt(static.get(('backend', 'boulder_16'), set()) | H('로딩 중'))},
        # 12-14 보너스 게임(minigame.p3d 자기 폰트) — 메모리 아껴 «자기 글 요소 글자 + 짧은 동적 글(≤14자, 이름 등)»
        'minigame': {ft: srt(static.get(('minigame', ft), set()) | dyn_short) for ft in ('boulder_16', 'Tt2001m__14')},
        # 12-14 음성 자막(tools/ksub_ps2.py)은 게임 중 Tt2001m__14 로 그림 → 자막 글자 보탬
        'ingame': {'Tt2001m__14': srt(set(allchars) | set(ksub_ps2.chars())),
                   # 12-14 실기(t37 옷가게 제목 «□□ - □□□» = 의상 이름, boulder_24): 실행 중 넣는 짧은 글(≤14자)도 보탬
                   'boulder_16': srt(static.get(('ingame', 'boulder_16'), set()) | dyn_short),
                   'boulder_24': srt(static.get(('ingame', 'boulder_24'), set()) | dyn_short)},
    }
    return plan


def fonts_in(p):
    out = []
    for l in run(os.path.join(GC, 'p3dfont.py'), p).splitlines():
        s = l.strip().split()
        if s and not l.startswith('#') and len(s) > 2 and s[1] == '크기': out.append(s[0])
    return out


def build_files():
    raw = J('work', 'raw'); tmp = J('work', 'poc'); os.makedirs(tmp, exist_ok=True)
    tsv = merged_tsv(tmp)
    chars = ''.join(sorted({c for l in open(tsv, encoding='utf-8') if not l.startswith('#') and '\t' in l
                            for c in l.rstrip('\n').split('\t', 1)[1] if '가' <= c <= '힣'}))
    alltxt = ''.join(l.rstrip('\n').split('\t', 1)[1] for l in open(tsv, encoding='utf-8') if '\t' in l and not l.startswith('#'))
    extra = ''.join(sorted({c for c in alltxt if ord(c) > 0x7E and not ('\uac00' <= c <= '\ud7a3') and c not in '¥'}))
    import ksub_ps2
    extra = ''.join(sorted(set(extra) | set(ksub_ps2.extra_chars())))      # 음성 자막의 « » 등(12-14)
    print('한글 글자', len(chars), '· 그 밖 글자(이미 있으면 건너뜀)', extra)
    out = {}; tex = {}
    # 튜토리얼 상자 문장(tools/tut_ps2.py, docs §22) — 배정 번호(0x80~)로 바꾼 한글이라 폰트 글자 계산에선 빼고 바이블에만
    import tut_ps2
    tsv_b = os.path.join(tmp, 'ui_bible.tsv')
    tb = tut_ps2.bible_entries(J('work', 'bible_E_ps2.tsv'))
    open(tsv_b, 'w', encoding='utf-8', newline='\n').write(open(tsv, encoding='utf-8').read() + ''.join('%d\t%s\n' % kv for kv in sorted(tb.items())))
    run(os.path.join(GC, 'biblebuild.py'), os.path.join(raw, 'srr2.p3d'), os.path.join(tmp, 'srr2.p3d'), tsv_b)
    out[SCROOBY + 'resource\\txtbible\\srr2.p3d'] = os.path.join(tmp, 'srr2.p3d')
    plan = font_plan(tsv, chars)
    for fn, fonts in plan.items():
        cur = os.path.join(raw, fn + '.p3d')
        for ft, cs in fonts.items():
            pre = os.path.join(tmp, 'f_%s_%s' % (fn, ft))
            # kfont 은 KS X 1001 완성형만 굽는다 — 그 밖 한글(예: 말장난 «똨» w_mvic_hom_05)은 --extra 로
            ex = extra + ''.join(c for c in cs if '가' <= c <= '힣' and len(c.encode('euc-kr')) != 2)
            for aw, ah, pg in ATLAS:                                       # 가장 작은 판부터(텍스처 총량 줄이기)
                r = subprocess.run(PY + [os.path.join(GC, 'kfont.py'), cur, '--font', ft, '--only', cs, '--extra', ex, '--atlas', str(aw),
                                         '--atlash', str(ah), '--pages', str(pg), '--out', pre] + (['--size', str(KSIZE.get((fn, ft), KSIZE.get(ft)))] if KSIZE.get((fn, ft), KSIZE.get(ft)) else []), capture_output=True, text=True, encoding='utf-8', env=ENV)
                if r.returncode == 0: break
            else: sys.exit('⛔ %s %s 아틀라스 못 맞춤\n%s' % (fn, ft, r.stdout))
            tex[(fn, ft)] = aw * ah * pg // 2
            nxt = os.path.join(tmp, '%s_%s.p3d' % (fn, ft))
            pngs = [pre + '_%s_p%d.png' % (ft, k) for k in range(pg)]
            run(os.path.join(GC, 'p3dinject.py'), cur, nxt, '--font', ft, '--png', *pngs, '--glyphs', pre + '_%s.glyphs' % ft)
            cur = nxt; print('  %s.p3d %-12s 한글 %d자 · 아틀라스 %dx%d×%d (%d KB)' % (fn, ft, len(cs), aw, ah, pg, tex[(fn, ft)] >> 10))
            check_glyphs(cur, ft, cs + ex)
        out[SCROOBY + fn + '.p3d'] = cur
        print('  %s.p3d 바꾼 폰트 텍스처 합 %d KB' % (fn, sum(v for (a, b), v in tex.items() if a == fn) >> 10))
    ik = SCROOBY + 'ingame.p3d'
    # 게임 중 Tt2001m__14(음성 자막) 아틀라스 18px 512×512 2장(tools/font_hires.py, docs §24 — 하스피 «나» 안, 글리프 폭·전진 그대로)
    if FONT_HIRES:
        import font_hires
        hb, (npg, nh, _) = font_hires.apply(open(out[ik], 'rb').read())
        hi = os.path.join(tmp, 'ingame_hires.p3d'); open(hi, 'wb').write(hb); out[ik] = hi
        print('  ingame.p3d Tt2001m__14 고해상도 %dpx · %d장(한글 %d자)' % (font_hires.PX, npg, nh))
        check_glyphs(hi, 'Tt2001m__14', plan['ingame']['Tt2001m__14'])
    # 튜토리얼 상자 글자 덩어리 그림 + 프레임 목록(ingame.p3d, docs §22)
    ti = os.path.join(tmp, 'ingame_tut.p3d'); open(ti, 'wb').write(tut_ps2.build_ingame(open(out[ik], 'rb').read())); out[ik] = ti
    # 음성 자막 문장 → 바이블 E 칸 뒤 (docs §20) · 줄바꿈 폭 = 게임 중 Tt2001m__14 실제 글리프 진행 폭
    global KSUB
    import ksub_ps2
    sys.path.insert(0, GC); import p3dfont
    f = [x for x in p3dfont.scan(out[SCROOBY + 'ingame.p3d']) if x['font']['name'] == 'Tt2001m__14'][0]
    adv = {g['code']: g['adv'] for g in f['glyphs']}
    blob, tab, st = ksub_ps2.build_data(adv)
    miss = sorted({c for c in blob.decode('utf-16-le') if c not in '\n\0 ' and ord(c) not in adv})
    if miss: sys.exit('⛔ 자막 글자가 Tt2001m__14 에 없음: %s' % ''.join(miss[:40]))
    bk = SCROOBY + 'resource\\txtbible\\srr2.p3d'
    nb, suboff = ksub_ps2.append_block(open(out[bk], 'rb').read(), blob)
    open(os.path.join(tmp, 'srr2_ksub.p3d'), 'wb').write(nb); out[bk] = os.path.join(tmp, 'srr2_ksub.p3d')
    KSUB = (tab, suboff)
    print('  음성 자막 %(lines)d줄 · 쪽 %(pages)d · 문장 %(blob)d B(바이블 E 뒤) · 표 %(table)d B(ELF) · 넘친 쪽 %(over)d' % st, '· 위치 0x%X' % suboff)
    # 로딩 신문 7장 — GC v0.9 한글 그림 이식(tools/news_port.py, docs §21)
    import news_port
    out.update(news_port.build(lambda n: p3dz.decompress(rcf.read('ART', n)), tmp))
    # P3DZ 로 다시 싸기(날바이트) + 왕복 검사
    packed = {}
    for k, p in out.items():
        u = bytearray(open(p, 'rb').read())
        assert u[:4] == b'P3D\xff' and struct.unpack_from('<I', u, 4)[0] == 12, k
        struct.pack_into('<I', u, 8, len(u))      # 파일 머리 chunkSize = 파일 크기(p3dinject 가 안 고침 — GC 로딩 화면 크래시 교훈)
        u = bytes(u)
        from p3d_walk import check_tree; check_tree(u, k)
        z = u if PACK_RAW else p3dz.compress(u)
        if not PACK_RAW: assert p3dz.decompress(z) == u
        packed[k] = z
    return packed


# ELF 수정(같은 크기 제자리) — docs §14: 게임 진입 HUD 힙(9번 Level Hud, 0x168420 PrepareHeaps)이 ingame 폰트 증가로 넘쳐 크래시
#   (크래시 스테이트 2개 모두 HUD 힙 top > 끝). 크기 상수 1,751,121 B(0x49d5c28f) → +512 KB 2,275,409 B(0x4a0ae148).
#   HUD 힙은 Default 힙(게임 중 맨 위 여유 ≈2.4 MB)에서 떼어 옴. 파일 위치 = 주소 - 0xFF000.
#   (12-14 시험 30) 튜토리얼 문장 조각 그림(텍스처 ≈+330 KB)으로 로딩 중 HUD 힙 끝 여유 −1,342 B 크래시 → 한 번 더 +512 KB 2,799,698 B(0x4a2ae148).
ELF_PATCH = [(0x168448 - 0xFF000, bytes.fromhex('d549013c8fc22134'), bytes.fromhex('3a4a013c48e12134'))]   # HUD 힙 +1 MB +256 KB(시험 37 넘침 −1,342 B, 12-14 밤)


# 상주(Persistent, 3번) 힙 = 1 MB × 배율 × 1.9(특수 모드 2.15) — 바이블 E 칸 뒤에 자막 문장(≈110 KB)을 붙여서 +0.2 → 2.1 / 2.35 (docs §20)
ELF_PATCH += [(0x168190 - 0xFF000, bytes.fromhex('f33f013c33332134'), bytes.fromhex('0640013c66662134')),
              (0x1681d0 - 0xFF000, bytes.fromhex('0940013c9a992134'), bytes.fromhex('1640013c66662134'))]
FONT_HIRES = True   # 게임 중 Tt2001m__14 고해상도(tools/font_hires.py)
MOVIE = True        # 동영상 7편 자막 구운 rmv(tools/movie_ps2.py, docs §23) — 원본 이하 크기라 «원래 자리 덮어쓰기»(P3DZ 아님, 덧붙이지 않음)
PROBE = False       # 정찰 훅(tools/probe.py, docs §18) — 자막 그리기 경로 찾는 시험판만
KSUB = None         # build_files 가 채움: (찾기 표, 문장 위치) → patch_elf 가 자막 코드·훅을 넣음


def patch_elf(f, fs):
    lba, size, _ = fs.iso['SLUS_206.24']
    pl = list(ELF_PATCH)
    if PROBE:
        import probe; pl += probe.patches(open(J('work', 'SLUS_206.24'), 'rb').read())
    import tut_ps2; pl += tut_ps2.elf_patches(open(J('work', 'SLUS_206.24'), 'rb').read())   # 튜토리얼 문자표(docs §22)
    if KSUB:
        import ksub_ps2; pl += ksub_ps2.elf_patches(open(J('work', 'SLUS_206.24'), 'rb').read(), *KSUB)
    for off, old, new in pl:
        f.seek(lba * 2048 + off); cur = f.read(len(old))
        assert cur == old, 'ELF 원본 바이트 다름 0x%X: %s' % (off, cur.hex())
        f.seek(lba * 2048 + off); f.write(new)
        f.seek(lba * 2048 + off); assert f.read(len(new)) == new
        print('  ELF +0x%X %s → %s' % (off, old.hex()[:16], new.hex()[:16] + ('… (%d B)' % len(new) if len(new) > 8 else '')))


def build_iso(packed, out_iso, inplace=None):
    D, base = rcf.directory('ART')
    src = rcf.ISO
    with open(src, 'rb') as f:
        fs = isofs.IsoFs(f); lba, size, _ = fs.iso['ART.RCF']
    assert lba * 2048 == base
    print('ISO 복사…'); shutil.copyfile(src, out_iso)
    with open(out_iso, 'r+b') as f:
        fs = isofs.IsoFs(f)
        patch_elf(f, fs)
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
        for k, z in (inplace or {}).items():
            hs, off, sz = names[k.lower()]
            idx = [i for i in range(cnt) if struct.unpack_from('<I', tab, 12 * i)[0] == hs]
            assert len(idx) == 1 and struct.unpack_from('<II', tab, 12 * idx[0] + 4) == (off, sz), k
            assert len(z) <= sz, ('원래 자리보다 큼', k, len(z), sz)
            f.seek(base + off); f.write(z + b'\0' * (sz - len(z)))
            struct.pack_into('<II', tab, 12 * idx[0] + 4, off, len(z))
            print('  %-50s %8d → %8d B @RCF+0x%X (제자리)' % (k, sz, len(z), off))
        f.seek(base + 0x810); f.write(tab)
        f.seek(base + end - 1); f.write(b'\0')                 # 마지막 파일 뒤 0x800 정렬까지 0
        new_size = end
        fs.set_file('ART.RCF', lba, new_size)
        sectors = lba + new_size // 2048 + 1 + TAIL_PAD   # ISO 끝 여백(끝 넘어 읽기 방지, docs §14)
        f.seek(sectors * 2048 - 1); f.write(b'\0')
        f.truncate(sectors * 2048)
        fs.grow(sectors)
    # 되읽기: RCF 로 다시 꺼내 같은지
    D2, b2 = rcf.directory_mod('ART', out_iso)
    assert len(D2) == len(D) and sorted(e[1] for e in D2) == sorted(e[1] for e in D)
    for k, z in list(packed.items()) + list((inplace or {}).items()):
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
    mv = None
    if MOVIE:
        import movie_ps2; mv = movie_ps2.build_all(lambda n: rcf.read('ART', n))
    build_iso(build_files(), out_iso, mv)
