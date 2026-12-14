# -*- coding: utf-8 -*-
r"""ingame.p3d 안 0x19005 그림(2의 거듭제곱 조각 PNG) 읽기·합치기 (2026-12-14 튜토리얼 상자)
  머리: pstr 이름 · u32 640 · u32 480 · u32 폭×256 · u32 높이×256 · u32 조각수×256 · u32 256 · u32 26214656
  조각(0x19001): pstr 이름 · u32 14000 · 폭 · 높이 · bpp(4) · 팔레트(1) · 0 · 형식(1=PNG) · 102402 · PNG 크기 → 0x19002: u32 크기 + PNG(P, tRNS)
  조각 배치: 가로 «폭 큰 것이 왼쪽», 세로 «높이 큰 것이 위»(행 우선)"""
import io, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'simpsons-kr-patch', 'tools'))
import p3d
from PIL import Image


def images(u):
    """{이름: (머리 값들, [조각 PIL RGBA…], 청크 off, 청크 크기)}"""
    out = {}; cur = None
    for depth, cid, off, dsz, csz in p3d.walk(u, 12):
        if cid == 0x19005 and depth == 0:
            n = u[off + 12]; cur = u[off + 13:off + 13 + n].rstrip(b'\0').decode('latin1')
            out[cur] = (struct.unpack_from('<7I', u, off + 13 + n), [], off, csz)
        elif cid == 0x19002 and cur and depth == 2:
            L = struct.unpack_from('<I', u, off + 12)[0]
            out[cur][1].append(Image.open(io.BytesIO(u[off + 16:off + 16 + L])))
        elif depth == 0 and cid != 0x19005: cur = None
    return out


def stitch(hdr, tiles):
    W, H = hdr[2] // 256, hdr[3] // 256
    im = Image.new('RGBA', (sum(t.size[0] for t in tiles[:1]) + 64, 64 + max(t.size[1] for t in tiles)))
    x = y = 0; rowh = 0; out = Image.new('RGBA', (512, 512))
    for t in tiles:
        if x + t.size[0] > ((W + 31) // 32) * 32 + 32 and x: x = 0; y += rowh; rowh = 0
        out.paste(t.convert('RGBA'), (x, y)); x += t.size[0]; rowh = max(rowh, t.size[1])
    return out.crop((0, 0, W, H))
