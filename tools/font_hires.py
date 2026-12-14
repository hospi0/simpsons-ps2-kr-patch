# -*- coding: utf-8 -*-
r"""게임 중 Tt2001m__14(음성 자막·UI 작은 글씨) 아틀라스 고해상도 (PS2, 2026-12-14, docs §24) — 하스피 «나» 안

GC tools/kfont2x.py build_pages 를 그대로 쓴다(글리프 폭·전진·베어링·코드는 그대로, 장·UV 만 새로):
  - 한글은 나눔고딕 Bold 로 13px×배율·기준선 11×배율 다시 그림(kfont 1배 = 13px·기준선 = 폰트 base 11 과 같은 방식)
  - 라틴·기호는 원래 칸 확대
  - 512×512 여러 장 — ⛔ GC 교훈: 1024 한 장은 게임이 멈춘다(GC docs/02 §9(3))
배율 18/13(≈1.38) → 2장 = 256 KB(4비트) · 1배 512×512 한 장(128 KB) 대비 +128 KB — HUD 힙 여유(시험 31 튜토리얼 244 KB) 안.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
GC = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'tools')
sys.path.insert(0, GC)

FONT = 'Tt2001m__14'
PX = 18                     # 다시 그릴 크기(1배 13px)
S1, B1 = 13, 11             # build.py KSIZE Tt2001m__14 = 13 · 폰트 base 11


def _k():
    import kfont2x as K
    K.FONT_NAME = FONT
    K.TTF = 'C:/claude/utils/font/nanum-gothic/NanumGothicBold.ttf'
    K.S1, K.B1 = S1, B1
    K.ROOT = ROOT                                   # 임시 PNG 를 GC 폴더가 아니라 이 프로젝트 work/uifont 에
    os.makedirs(os.path.join(ROOT, 'work', 'uifont'), exist_ok=True)
    return K


def apply(p3d_bytes):
    """p3d(1배 Tt2001m 든 것) → 고해상도 장으로 바꾼 p3d, (장 수, 한글 수)"""
    K = _k()
    pngs, graw, nh, pages = K.build_pages(p3d_bytes, scale=PX / S1)
    if len(pngs) > 2: sys.exit('⛔ %s 장 %d > 2 (메모리 예산 256 KB)' % (FONT, len(pngs)))
    real = K.apply_pages
    # GC apply_pages 의 «대체 글리프 0x7F7F 있어야» 검사는 GC boulderK16 전용 — PS2 원래 폰트에 있는지 보고 같을 때만 요구
    f1 = K.k16(p3d_bytes)
    has7f = any(g['code'] == 0x7F7F for g in f1['glyphs'])
    if has7f:
        out = real(p3d_bytes, pngs, graw)
    else:
        src = open(K.__file__, encoding='utf-8').read()
        ns = dict(K.__dict__)
        exec(compile(src.replace(" or 0x7F7F not in cs", ""), K.__file__, 'exec'), ns)
        ns['FONT_NAME'] = FONT; ns['ROOT'] = ROOT
        out = ns['apply_pages'](p3d_bytes, pngs, graw)
    f2 = K.k16(out)
    assert len(f2['glyphs']) == len(f1['glyphs'])
    return out, (len(pngs), nh, pages)


if __name__ == '__main__':
    # 미리보기: 1배 아틀라스 일부 | 고해상도 장 일부 (4배)
    sys.stdout.reconfigure(encoding='utf-8')
    src = open(sys.argv[1], 'rb').read()
    out, (np_, nh, pages) = apply(src)
    print('장', np_, '한글', nh)
    from PIL import Image
    pages[0].crop((0, 0, 200, 120)).resize((800, 480), Image.NEAREST).save(os.path.join(ROOT, 'work', 'uifont', '미리보기_Tt2001m_고해상도_4배.png'))
