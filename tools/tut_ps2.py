# -*- coding: utf-8 -*-
r"""튜토리얼 상자 한글화 (PS2, 2026-12-14, docs §22) — 하스피 «버튼 아이콘은 원래 그림 그대로»

상자 = FeSprite «TutorialMessage»(Hud.pag IconAndMessage · Tutorial.pag walkietalkie, ingame.p3d 0x18006 청크 둘).
  글자마다: 문자표 ELF 0x485c48[문자 u16](u8 프레임 번호) → 요소의 프레임 목록(pstr 이름 80개) → 같은 이름 + ".png" 그림(0x19005).
  '\'(0x5C) = 줄바꿈 · 줄마다 가운데 정렬 · 글자 폭 = 그림 머리 폭(×256).
방법(엔진이 아이콘·정렬·줄바꿈을 그대로 처리):
  1) 한글 음절 108자 → 안 쓰는 문자 번호 0x80~0xFF(쓰는 것 0xA1 0xA7 0xA9 0xAE 0xB5 0xBF 빼고)에 배정
  2) 음절 그림 «kNNN.png»(32×32 한 조각, 4비트 팔레트 PNG) 108장을 ingame.p3d 에 덧붙임
  3) 두 0x18006 요소의 프레임 목록 끝에 «kNNN» 108개 붙이고 개수 80 → 188
  4) ELF 문자표[번호] = 80 + i
  5) 바이블 TUTORIAL 문장 = GC work/tut/tut_ko.tsv(키 = 바이블 키 해시, «\n» → '\') 를 배정 번호로 바꾼 문자열
"""
import io, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'tools'))
from PIL import Image, ImageDraw, ImageFont, ImageFilter

TSV = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'work', 'tut', 'tut_ko.tsv')
FONT = 'C:/claude/utils/font/nanum-gothic/NanumGothicExtraBold.ttf'
CHARMAP = 0x485c48
USED = {0xA1, 0xA7, 0xA9, 0xAE, 0xB5, 0xBF} | {0x85, 0xA0, 0xAD}   # 엔진 기호 + 줄바꿈·공백으로 오인될 수 있는 번호(NEL·NBSP·SHY)
NFRAME0 = 80
BISECT_NO_LIST = False   # 가르기: True 면 그림만 넣고 프레임 목록·개수는 그대로(docs §22 시험 19)
GLYPH_H = 30                     # 영문 글자 그림 높이(머리 높이 30)
FONT_PX = 25
SYMS = set(" !#$,-.:?/+[]@¡§®¿µ©0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")   # 원래 엔진이 아는 글자(문자표에 있는 것)


def load():
    """[(바이블 키 해시, 한국어(\\n 줄바꿈))]"""
    out = []
    for l in open(TSV, encoding='utf-8'):
        if l.startswith('#') or '\t' not in l: continue
        k, v = l.rstrip('\n').split('\t', 1)
        out.append((int(k, 16), v))
    return out


ICONS = set('+[]@¡©®¿µ§')          # 엔진 아이콘 기호(문자표 프레임 70~79 = but_*)
RUN_H = 60                         # 조각 그림 높이 = 버튼 아이콘 높이(60) — 엔진은 줄 안에서 아래 맞춤, 글자는 그 안 세로 가운데
RUN_PX = 40                        # 글자 크기(아이콘 60 대비 GC 와 같은 비율 ≈ 0.67)
PAD = 10                           # 아이콘과 이웃한 공백 몫(그림 안 투명 여백)


def segments(v):
    """문장 → 줄마다 [('i', 기호) | ('r', (글, 왼쪽여백, 오른쪽여백))] — 아이콘 사이 글자 덩어리를 통그림 하나로"""
    out = []
    for line in v.split('\\n'):
        segs = []; i = 0
        while i < len(line):
            c = line[i]
            if c in ICONS:
                segs.append(('i', c)); i += 1; continue
            j = i
            while j < len(line) and line[j] not in ICONS: j += 1
            raw = line[i:j]; txt = raw.strip()
            if txt:
                segs.append(('r', (txt, PAD if raw[:1] == ' ' and i > 0 else 0, PAD if raw[-1:] == ' ' and j < len(line) else 0)))
            elif raw and segs and j < len(line):
                segs.append(('s', ' '))
            i = j
        out.append(segs)
    return out


def runs():
    """모든 문장의 글자 덩어리(중복 없이, 나온 순서)"""
    seen = []
    for _, v in load():
        for segs in segments(v):
            for t, x in segs:
                if t == 'r' and x not in seen: seen.append(x)
    return seen


def codes():
    """덩어리 → (배정 문자 번호, 프레임 번호)"""
    free = [c for c in range(0x80, 0x100) if c not in USED]
    rs = runs()
    if len(rs) > len(free): sys.exit('⛔ 덩어리 %d > 빈 번호 %d' % (len(rs), len(free)))
    if NFRAME0 + len(rs) > 256: sys.exit('⛔ 프레임 %d > 255' % (NFRAME0 + len(rs)))
    return {r: free[i] for i, r in enumerate(rs)}, {r: NFRAME0 + i for i, r in enumerate(rs)}


def encode(v):
    cm, _ = codes()
    lines = []
    for segs in segments(v):
        o = ''
        for t, x in segs:
            o += chr(cm[x]) if t == 'r' else x
        # ★ 줄 앞뒤에 원래 공백(space.png 20×20) — 상자는 «마지막에 걸린 그림» 크기로 배율·기준점을 잡는다(0x3001a8 요소 크기 ÷ 현재 그림).
        #   마지막이 큰 덩어리(폭 359)면 줄 전체가 왼쪽으로 ≈214 px 밀림(시험 31 실기·스테이트). 앞뒤 같은 폭이라 가운데는 그대로.
        lines.append(' ' + o + ' ')
    return '\\'.join(lines)


def render_run(key):
    """(글, 왼쪽, 오른쪽 여백) → RGBA (폭, RUN_H) — 흰 글자 · 검은 테두리 3 px · 아래오른쪽 그림자, 세로 가운데"""
    txt, pl, pr = key
    S = 4
    f = ImageFont.truetype(FONT, RUN_PX * S)
    tw = int(f.getlength(txt)) + 16 * S
    W, H = tw, RUN_H * S
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).text((8 * S, H // 2), txt, font=f, fill=255, anchor='lm')
    ink = mask.point(lambda v: 255 if v > 110 else 0)
    outline = ink.filter(ImageFilter.MaxFilter(2 * 3 * S + 1))
    shadow = Image.new('L', (W, H), 0); shadow.paste(outline, (2 * S, 2 * S))
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    im.paste((20, 20, 30, 255), (0, 0), shadow.point(lambda v: 200 if v else 0))
    im.paste((10, 10, 10, 255), (0, 0), outline)
    im.paste((255, 255, 255, 255), (0, 0), mask)
    im = im.resize((W // S, RUN_H), Image.LANCZOS)
    a = im.getchannel('A').point(lambda v: 255 if v > 100 else 0); im.putalpha(a)
    bb = a.getbbox()
    core = im.crop((bb[0], 0, bb[2], RUN_H))
    out = Image.new('RGBA', (core.size[0] + pl + pr, RUN_H), (0, 0, 0, 0)); out.paste(core, (pl, 0))
    return out


def cuts(n, top=128):
    """원본 조각 규칙(ingame·frontend 큰 그림 전수 일치): 남은 길이 이하 가장 큰 2의 거듭제곱(32~top, 없으면 32), 다음 조각은 2칸 겹쳐 시작"""
    out = []; rem = n; pos = 0
    while rem > 0:
        p = top
        while p > 32 and p > rem: p //= 2
        out.append((pos, p)); pos += p - 2; rem -= p - 2
    return out


def glyph(ch):
    """음절 하나 → RGBA (폭, 30) — 흰 글자 · 검은 테두리 2 px · 아래오른쪽 그림자(영문 글자 그림 모양)"""
    S = 4
    f = ImageFont.truetype(FONT, FONT_PX * S)
    W = 32 * S; H = 32 * S
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).text((W // 2, H // 2 + 1 * S), ch, font=f, fill=255, anchor='mm')
    ink = mask.point(lambda v: 255 if v > 110 else 0)
    outline = ink.filter(ImageFilter.MaxFilter(2 * 2 * S + 1))
    shadow = Image.new('L', (W, H), 0); shadow.paste(outline, (2 * S, 2 * S))
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    im.paste((20, 20, 30, 255), (0, 0), shadow.point(lambda v: 200 if v else 0))
    im.paste((10, 10, 10, 255), (0, 0), outline)
    im.paste((255, 255, 255, 255), (0, 0), mask)
    im = im.resize((32, 32), Image.LANCZOS)
    a = im.getchannel('A').point(lambda v: 255 if v > 100 else 0); im.putalpha(a)
    bb = a.getbbox()
    return im, (bb[2] - bb[0] + 2 if bb else 20)


_TPL = None


def template_png():
    """원본 영문 글자 그림(letterA.png 첫 조각)의 IHDR·PLTE·tRNS 바이트 — GC 교훈(reference_pure3d_image_inject):
    «팔레트를 새로 만들지 말고 원본 IHDR·PLTE·tRNS 를 바이트째 물려받고 IDAT 만 갈아 끼운다» · zlib 수준 6(78 9c)"""
    global _TPL
    if _TPL is None:
        import p3d
        u = open(os.path.join(ROOT, 'work', 'raw', 'ingame.p3d'), 'rb').read(); cur = None
        for depth, cid, off, dsz, csz in p3d.walk(u, 12):
            if cid == 0x19005 and depth == 0: n = u[off + 12]; cur = u[off + 13:off + 13 + n].rstrip(b'\0')
            if cid == 0x19002 and cur == b'letterA.png':
                L = struct.unpack_from('<I', u, off + 12)[0]; png = u[off + 16:off + 16 + L]; break
        ch = {}; p = 8
        while p < len(png):
            l = struct.unpack('>I', png[p:p + 4])[0]; ch[png[p + 4:p + 8]] = png[p:p + 12 + l]; p += 12 + l
        pl = ch[b'PLTE'][8:-4]; tr = ch[b'tRNS'][8:-4]
        pal = [(pl[3 * i], pl[3 * i + 1], pl[3 * i + 2], tr[i] if i < len(tr) else 255) for i in range(len(pl) // 3)]
        _TPL = (ch[b'IHDR'], ch[b'PLTE'], ch[b'tRNS'], pal)
    return _TPL


def png4(im):
    """RGBA(32×32) → 원본 letterA.png 와 IHDR·PLTE·tRNS 가 «바이트까지 같은» PNG — 화소는 그 팔레트의 가장 가까운 칸, IDAT 한 덩어리·zlib 6
    ⛔ 시험 17~24: 자작 팔레트·zlib 9·tRNS 1칸 등 원본과 다른 PNG 는 게임 진입 때 그 그림에서 멈춤"""
    import zlib
    ihdr, plte, trns, pal = template_png()
    W, H = im.size; px = im.load(); cache = {}
    d = bytearray(ihdr[8:-4]); struct.pack_into('>II', d, 0, W, H)          # 원본 IHDR(4비트 팔레트)에서 크기만
    ihdr = struct.pack('>I', 13) + b'IHDR' + bytes(d) + struct.pack('>I', __import__('zlib').crc32(b'IHDR' + bytes(d)) & 0xffffffff)
    def near(c):
        if c in cache: return cache[c]
        r, g, b, a = c
        if a < 128:
            k = min(range(len(pal)), key=lambda i: (pal[i][3] > 0, pal[i][3]))     # 가장 투명한 칸
        else:
            k = min((i for i in range(len(pal)) if pal[i][3] >= 200),
                    key=lambda i: (pal[i][0] - r) ** 2 + (pal[i][1] - g) ** 2 + (pal[i][2] - b) ** 2)
        cache[c] = k; return k
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        row = [near(px[x, y]) for x in range(W)]
        for x in range(0, W, 2): raw.append((row[x] << 4) | (row[x + 1] if x + 1 < W else 0))
    def ch(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + ihdr + plte + trns + ch(b'IDAT', zlib.compress(bytes(raw), 6)) + ch(b'IEND', b'')


def glyph_tile(ch):
    """음절 → (32×32 RGBA 왼쪽 맞춤, 폭) — 엔진은 조각 왼쪽에서 «머리 폭»만큼, 위에서 30 줄을 쓴다"""
    g, _ = glyph(ch)
    bb = g.getchannel('A').getbbox()
    t = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
    t.paste(g.crop((bb[0], 0, bb[2], 32)), (0, 0))
    # ⛔ 한 조각(32×32) 그림은 머리 폭·높이 «30 이하» — 원본 ingame·frontend·bootup 1조각 그림 전부 8~30, 31 부터는 조각 2개.
    #   폭 31 이면 엔진이 둘째 조각을 읽어(배열 밖) 진입 크래시(시험 26, TLB Miss pc=0x3300c0 addr=0x18). 잉크는 최대 30 이라 잘리지 않음.
    ink = bb[2] - bb[0]
    assert ink <= 30, (ch, ink)
    return t, min(30, ink + 1)


def pstr(name):
    """★ 길이는 4의 배수(NUL 로 채움) — 원본 이름 문자열 전부 그렇다(ingame·frontend·bootup 실측). 아니면 로더가 그 자리에서 멈춤(시험 24 k000.png)"""
    # ★ 원본 규칙(ingame 0x19005·0x18100·0x18006 목록 전수): 4의 배수로 NUL 채움, 이미 4의 배수면 NUL 없음('\x08but_hand')
    b = name.encode('latin1')
    b += b'\0' * ((-len(b)) % 4)
    return bytes([len(b)]) + b


def image_chunk(name, tile, w):
    png = png4(tile)
    c2 = struct.pack('<IIII', 0x19002, 16 + len(png), 16 + len(png), len(png)) + png
    d1 = 12 + len(pstr(name)) + 28
    c1 = struct.pack('<III', 0x19001, d1, d1 + len(c2)) + pstr(name) + struct.pack('<7I', 14000, 32, 32, 4, 1, 0, 1) + c2
    d5 = 12 + len(pstr(name)) + 25
    # ★ 머리 = 640·480·폭×256·높이×256·«가로 조각 수×256»·«세로 조각 수×256» + «0x00 한 바이트»
    #   ⛔ 세로 조각 수를 1(=1/256)로 넣었더니 HUD 힙에 ~64 MB 할당 → 힙 끝 표시 0x4fc9000 → 진입 멈춤(시험 17~25, PCSX2 emulog TLB Miss addr=0)
    # ★ (이전 주석) 머리 = 값 6개 + «0x00 한 바이트»(원본 0x19005 전부 25 B — ingame 222·bootup 12·frontend 150 개 실측).
    #   ⛔ 이 바이트가 없으면 그림마다 1 B 씩 어긋나 로더가 파일 끝을 넘어 읽음 → 진입·부팅 크래시(시험 17~22)
    return struct.pack('<III', 0x19005, d5, d5 + len(c1)) + pstr(name) + struct.pack('<6I', 640, 480, w * 256, GLYPH_H * 256, 1 * 256, 1 * 256) + b'\0' + c1


def image_chunk_multi(name, im):
    """RGBA 그림 → 0x19005(머리: 이름 · 640 · 480 · 빈 pstr · 폭 · 높이 · 조각 수 · 1) + 조각마다 0x19001(14000·w·h·4·1·0·1)+0x19002(PNG)
    조각 = cuts() 규칙, 행 우선(원본 hrticket·lock·helptext 순서), 이웃 조각은 2칸 겹침(원본 letterA·letterW 경계 열 일치)"""
    W, H = im.size
    cx, cy = cuts(W), cuts(H)
    kids = b''
    for y0, sh in cy:
        for x0, sw in cx:
            t = Image.new('RGBA', (sw, sh), (0, 0, 0, 0))
            t.paste(im.crop((x0, y0, min(W, x0 + sw), min(H, y0 + sh))), (0, 0))
            png = png4(t)
            c2 = struct.pack('<IIII', 0x19002, 16 + len(png), 16 + len(png), len(png)) + png
            d1 = 12 + len(pstr(name)) + 28
            kids += struct.pack('<III', 0x19001, d1, d1 + len(c2)) + pstr(name) + struct.pack('<7I', 14000, sw, sh, 4, 1, 0, 1) + c2
    d5 = 12 + len(pstr(name)) + 25
    head = pstr(name) + struct.pack('<II', 640, 480) + b'\0' + struct.pack('<4I', W, H, len(cx) * len(cy), 1)
    assert len(head) == len(pstr(name)) + 25
    return struct.pack('<III', 0x19005, d5, d5 + len(kids)) + head + kids


def targets_now(d):
    import p3d
    return [off for depth, cid, off, dsz, csz in p3d.walk(bytes(d), 12) if cid == 0x18006 and bytes(d[off + 13:off + 28]) == b'TutorialMessage']


def build_ingame(u):
    """ingame.p3d(풀린 것) → 글자 덩어리 그림 «tNNN.png» + 두 TutorialMessage 목록에 «tNNN» + 두 페이지 자원 등록"""
    import p3d
    rs = runs()
    names = ['t%03d' % i for i in range(len(rs))]
    chunks = list(p3d.walk(u, 12))
    d = bytearray(u)
    targets = sorted([off for depth, cid, off, dsz, csz in chunks if cid == 0x18006 and u[off + 13:off + 28] == b'TutorialMessage'], reverse=True)
    assert len(targets) == 2, targets
    add = b''.join(pstr(n) for n in names)
    for t in ([] if BISECT_NO_LIST else targets):
        cid, dsz, csz = struct.unpack_from('<III', d, t)
        p = t + 12; p += 1 + d[p]; cp = p + 40
        assert struct.unpack_from('<I', d, cp)[0] == NFRAME0
        d[t + csz:t + csz] = add
        struct.pack_into('<III', d, t, cid, dsz + len(add), csz + len(add))
        struct.pack_into('<I', d, cp, NFRAME0 + len(names))
        for depth, c, off, ds, cs in chunks:
            if off < t < off + cs and off != t:
                struct.pack_into('<I', d, off + 8, struct.unpack_from('<I', d, off + 8)[0] + len(add))
    # ★ 페이지마다 «자원 등록» 0x18100 = pstr(자원 이름) + u32 1 + pstr(경로). 엔진은 목록 이름 → 등록 → 경로 끝 이름의 그림을 찾는다.
    #   ⛔ 등록이 없으면 그림을 못 찾아 FeSprite 그림이 NULL → 튜토리얼 직전 크래시(시험 28, emulog TLB Miss pc=0x300804).
    #   두 TutorialMessage 가 든 페이지(Tutorial.pag·Hud.pag)의 마지막 0x18100 뒤에 108개 넣는다.
    chunks = list(p3d.walk(bytes(d), 12))
    reg = b''
    for n in names:
        body = pstr(n) + struct.pack('<I', 1) + pstr('images\\%s.png' % n)
        reg += struct.pack('<III', 0x18100, 12 + len(body), 12 + len(body)) + body
    pages = [(off, ds, cs) for depth, c, off, ds, cs in chunks if c == 0x18002 and any(off < t < off + cs for t in targets_now(d))]
    assert len(pages) == 2, pages
    for poff, pds, pcs in sorted(pages, reverse=True):
        last = max(off + cs for depth, c, off, ds, cs in chunks if c == 0x18100 and poff < off < poff + pcs)
        d[last:last] = reg
        for depth, c, off, ds, cs in chunks:
            if off < last < off + cs:
                struct.pack_into('<I', d, off + 8, struct.unpack_from('<I', d, off + 8)[0] + len(reg))
        chunks = list(p3d.walk(bytes(d), 12))
    top = [(off, cs) for depth, c, off, ds, cs in chunks if depth == 0 and c == 0x19005]
    at = top[-1][0] + top[-1][1]
    assert at < min(targets)
    d[at:at] = b''.join(image_chunk_multi('t%03d.png' % i, render_run(r)) for i, r in enumerate(rs))
    struct.pack_into('<I', d, 8, len(d))
    from p3d_walk import check_tree; check_tree(bytes(d), 'ingame+tut')
    return bytes(d)


def build_bootup(u):
    """bootup.p3d(상주, 풀린 것) → 음절 그림 108장 덧붙임 — 그림은 이름으로 전역 검색(폰트도 bootup 사본을 씀, docs §14)"""
    import p3d
    sy = syllables()
    chunks = list(p3d.walk(u, 12))
    tops = [(off, c, cs) for depth, c, off, ds, cs in chunks if depth == 0]
    proj = [off for off, c, cs in tops if c == 0x18000]
    at = proj[0] if proj else len(u)
    imgs = b''.join(image_chunk('k%03d.png' % i, *glyph_tile(c)) for i, c in enumerate(sy))
    d = bytearray(u); d[at:at] = imgs
    struct.pack_into('<I', d, 8, len(d))
    from p3d_walk import check_tree; check_tree(bytes(d), 'bootup+tut')
    return bytes(d)


def elf_patches(elf):
    """문자표[배정 번호] = 80 + i"""
    cm, fm = codes(); out = []
    # ⛔ FeSprite 가 문자표를 «lb»(부호 있는 바이트)로 읽는다 → 프레임 128 이상이 음수 → 배열 밖 NULL → 튜토리얼 직전 크래시(시험 27,
    #    emulog TLB Miss pc=0x3082e8 addr=0). 원본 최대 79 라 문제없었음. 세 곳 lb → lbu(opcode 0x20 → 0x24).
    for va in (0x300560, 0x300688, 0x300b18):
        fo = va - 0xFF000
        w = struct.unpack_from('<I', elf, fo)[0]
        assert w == 0x80450000, (hex(va), hex(w))      # lb $a1, 0($v0)
        out.append((fo, struct.pack('<I', w), struct.pack('<I', (w & 0x03FFFFFF) | (0x24 << 26))))
    for s, c in cm.items():
        fo = CHARMAP + c - 0xFF000
        assert elf[fo] == 0, '문자표 0x%X 가 비어 있지 않음' % c
        out.append((fo, b'\0', bytes([fm[s]])))
    return out


def bible_entries(bible_tsv):
    """{바이블 색인: 배정 번호 문자열} — ⛔ 부호 뒤 공백 «안» 지움(하스피 12-14 «공백은 이 상자 예외»: «¡ : 점프»)"""
    idx = {int(l.split('\t', 1)[0], 16): i for i, l in enumerate(open(bible_tsv, encoding='utf-8'))}
    return {idx[k]: encode(v) for k, v in load()}


def preview(path):
    """엔진 배치 흉내(줄마다 가운데·아래 맞춤, 아이콘 = 원본 그림) — 위: 원문 글자 그림 / 아래: 한글 덩어리 그림. 텍스처 화소 그대로(화면은 ≈0.47배)"""
    import tutkr
    tutkr.INGAME = os.path.join(ROOT, 'work', 'raw', 'ingame.p3d'); spr = tutkr.sprites()
    icon = {k: spr[v] for k, v in tutkr.ICON.items()}
    sp = spr['space'].size[0]
    lab = ImageFont.truetype('C:/claude/utils/font/nanum-gothic/NanumGothicBold.ttf', 18)
    blocks = []
    for k, v in load():
        rows = []
        for segs in segments(v):
            parts = [icon[x] if t == 'i' else (render_run(x) if t == 'r' else sp) for t, x in segs]
            w = sum(p if isinstance(p, int) else p.size[0] for p in parts) or 1
            row = Image.new('RGBA', (w, 64), (0, 0, 0, 0)); x = 0
            for p in parts:
                if isinstance(p, int): x += p; continue
                row.alpha_composite(p, (x, 64 - p.size[1])); x += p.size[0]
            rows.append(row)
        W = max(r.size[0] for r in rows); b = Image.new('RGBA', (W, 66 * len(rows)), (0, 0, 0, 0))
        for i, r in enumerate(rows): b.alpha_composite(r, ((W - r.size[0]) // 2, 66 * i))
        blocks.append(('%x' % k, b))
    W = max(b.size[0] for _, b in blocks) + 40
    sheet = Image.new('RGBA', (W, sum(b.size[1] + 40 for _, b in blocks) + 10), (70, 80, 120, 255)); d = ImageDraw.Draw(sheet); y = 10
    for k, b in blocks:
        d.text((8, y), k, font=lab, fill=(255, 255, 0, 255)); sheet.alpha_composite(b, ((W - b.size[0]) // 2, y + 26)); y += b.size[1] + 40
    sheet.convert('RGB').save(path)


def stats():
    rs = runs(); tex = 0; n = 0
    for r in rs:
        im = render_run(r); a = sum(s for _, s in cuts(im.size[0])) * sum(s for _, s in cuts(im.size[1])); tex += a; n += len(cuts(im.size[0])) * len(cuts(im.size[1]))
    return len(rs), n, tex


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1] == 'preview':
        for k, v in load(): encode(v)
        n, ns, tex = stats()
        print('문장', len(load()), '덩어리', n, '조각', ns, '텍스처 %d 화소 = 4비트 %d B' % (tex, tex // 2))
        preview(sys.argv[2])
