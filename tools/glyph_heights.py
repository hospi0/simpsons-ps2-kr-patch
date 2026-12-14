# -*- coding: utf-8 -*-
r"""p3d 폰트의 글자별 잉크 높이 재기 — 영문 대문자 vs 한글(한글 크기 맞추기, 12-14 «미션 목표 너무 작음»)
  python tools/glyph_heights.py <p3d> <폰트> [글자들]"""
import sys, io, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'simpsons-kr-patch', 'tools'))
import p3dfont
from PIL import Image
sys.stdout.reconfigure(encoding='utf-8')


def heights(p3d, font, chars):
    f = [x for x in p3dfont.scan(p3d) if x['font']['name'] == font][0]
    pages = f.get('pngs') or [f['png']]
    ims = [Image.open(io.BytesIO(p)).convert('RGBA') for p in pages]
    out = {}
    for g in f['glyphs']:
        ch = chr(g['code']) if g['code'] < 0x10000 else '?'
        if ch not in chars: continue
        im = ims[g.get('tex', 0)] if len(ims) > 1 else ims[0]
        W, H = im.size
        x0 = round(g['u0'] * W); x1 = round(g['u1'] * W); y0 = H - round(g['v1'] * H); y1 = H - round(g['v0'] * H)
        a = im.crop((x0, y0, x1, y1)).getchannel('A').point(lambda v: 255 if v > 80 else 0)
        bb = a.getbbox()
        out[ch] = (bb[1], bb[3], bb[3] - bb[1], x1 - x0, round(g['adv'], 1)) if bb else None
    return out


if __name__ == '__main__':
    for ch, v in heights(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'THEMhgk마지와대화하기스타트').items():
        print(ch, '잉크 위%s 아래%s 높이%s · 칸폭%s · 진행%s' % v if v else '-')
