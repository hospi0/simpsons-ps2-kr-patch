# -*- coding: utf-8 -*-
r"""음성 자막 (PS2, 2026-12-14, docs §19~20) — GC v0.9 자막 표(voice_ko.tsv)를 게임 폰트로 직접 그린다.

자료
  · 문장(UTF-16LE, 줄 사이 0x000A, NUL 끝) → 바이블 E 칸 문자열 영역 «뒤에» 덧붙임(append_block).
    ⛔ 로더가 u16 0x005C('\')를 0x000A 로 바꾼다 → 이진 자료는 여기 두지 않는다(문장에 '\' 없음 검사).
  · 찾기 표(쪽마다 8 B: 열쇠 = dialog.rcf 목차 해시 · 낱말2 = 문장 위치(바이트, 20비트) | 줄 수<<20 | 시작 시각(0.1초)<<23)
    → ELF .data 빈 구역(DATA, 열쇠·쪽 순 정렬).
코드 (ELF .data 빈 구역 CODE, keystone)
  · 훅 1 FePage::Display 0x2f80d0 입구(시험 10·11 은 FeLayer 0x3138c8) — 8 ms 에 한 번(EE Count) ks_main:
      재생기 목록(머리 [0x42d108], 다음 +4) 중 daSoundClipStreamPlayer(vptr 0x474600)·상태(+0x44) 4·리소스(+0x5C)
      → 열쇠 [[res+8]] 로 표 찾기 → 처음 본 열쇠면 시작 시각 기록 → 지난 시간으로 쪽 고르기
      → 언어 객체(vptr 0x488c00, +0x10 'E', 상주 힙에서 한 번 찾아 기억) +0x28 문자열 영역 + SUBOFF + 위치
      → 폰트(훅 2 가 잡아 둔 Tt2001m__14)로 그림자·본문 그리기:
         rc=**0x4338e8(칸 +8 표: 0x80 push · 0x88 pop) · 0x329830 scale(ctx,1/s·SCALE) · 0x329800 translate(ctx,x,y,0)
         폰트 칸 0x70 SetColour(+0x24) · 칸 0x50 DisplayText(문자열, 플래그) — FeText::Display 0x301dc8 과 같은 순서
  · 훅 2 FeText::Display 0x301dc8 입구 — 그 요소 폰트(+0xDC)가 Tt2001m__14(이름 해시 D229DA85 5F611EFD)면 기억.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

GCW = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'work')
VOICE_TSVS = [os.path.join(GCW, 'v09', 'sub_all.tsv'), os.path.join(GCW, 'snd', 'voice_ko.tsv'),
              os.path.join(ROOT, 'data', 'voice_ps2_ko.tsv')]   # + PS2 튜토리얼 변형 8줄(GC 는 뺐음)   # GC v0.9 자막 = 대본 대화 + 받아쓰기(docs/08 §196)
PUNCT = ',.!?…~:;'

CODE = 0x43ec00                 # .data 0 구간 0x43eb8c~0x448b88(docs §17) — 앞 0x43eb60 표는 최대 10칸(0x4053b0, a0<10)이라 0x43eb88 까지
DATA = 0x43f800
TABLE = DATA + 0x80
LIMIT = 0x448b80                # 0 구간 끝(0x448b88) 앞
ELF_DELTA = 0xFF000

# 화면 배치(첫 시험 값 — 실기 스샷 보고 맞춘다)
# ★ 12-14 시험 34 하스피 «미션 목표보다 자글거리고 비뚤비뚤»: SCALE 1 은 폰트 1단위 = PS2 1.285 px(화면 폭 ≈498 단위)로 «확대»돼 화소가 고르지 않게 늘어남.
#   미션 목표(MissionInfo, 같은 font1_14 = Tt2001m)는 1배 이하 → 매끈. ⇒ SCALE = 498/640(1단위 = 1 px), 위치·줄바꿈 폭은 같은 화면 자리로 환산.
SCALE = 1.0                               # 폰트 배율(게임 1/s 에 곱함) — 12-14 하스피 «이전배율»: 498/640 시험(35) 뒤 1.0 으로 되돌림(진짜 원인은 겹쳐 그리기)
_K = 1.0 / SCALE
X, Y, LINEH = 249.0 * _K, 72.0 * _K, 16.0    # 배율 뒤 폰트 단위 공간(왼쪽 아래 0, 화면 폭 ≈ 640 단위) · 아랫줄 기준 · 줄 간격(폰트 단위 — 글자와 같이 줄어듦)
SHDX, SHDY = 2.0, -2.0
COLOR, SHCOLOR = 0xFFFFFFFF, 0xFF000000   # ARGB — 글자 흰색 · 테두리 검정(예전 = FeText 그림자 0xC0000000 한 번)
# ★12-15 하스피 «큐브판처럼 흰 글자 검은 테두리»: 반투명 그림자 1번 → 검은 글자를 여덟 방향으로 깔고 흰 글자(폰트 단위, 1단위 = PS2 1.285 px)
OUTR = 1.1
OUTLINE = [(-OUTR, 0), (OUTR, 0), (0, -OUTR), (0, OUTR)] + [(x * OUTR * .75, y * OUTR * .75) for x in (-1, 1) for y in (-1, 1)]
OUTTAB = 0x43f700                         # 방향 표 8×(x, y) float — 코드(0x43ec00~)와 DATA(0x43f800) 사이
FLAGS = 1                                 # DisplayText 플래그(1 = 가로 가운데 — 미션 목표 실측)
WRAP = int(440 * _K)                      # 한 줄 최대 폭(폰트 단위) — 예전 화면 폭(440/498)과 같은 자리
MAXLINES = 3
GATE_TICKS = 8 * 294912                   # 8 ms (EE Count 294.912 MHz)

FONT_H = (0xD229DA85, 0x5F611EFD)         # Tt2001m__14 이름 해시(스테이트 실측)


def durations():
    """dialog.rcf 이름(확장자 없는 바닥 이름, 소문자) → (해시, 초) — RSD4VAG 1채널 24 kHz, 자료 0x800 부터"""
    import rcf
    out = {}
    for nm, hs, off, sz in rcf.directory('DIALOG')[0]:
        b = nm.replace('\\', '/').rsplit('/', 1)[-1].rsplit('.', 1)[0].lower()
        out[b] = (hs, max(0.3, (sz - 0x800) / 16 * 28 / 24000.0))
    return out


def load_subs():
    """[(이름, 해시, 초, [쪽 문장…])] — 부호 뒤 공백 지움(전 프로젝트 규칙)"""
    import re
    dur = durations(); out = []; miss = []; seen = set()
    for l in (x for t in VOICE_TSVS for x in open(t, encoding='utf-8')):
        p = l.rstrip('\n').split('\t')
        if len(p) < 2 or p[0] == '이름' or p[0].startswith('#') or not p[1].strip(): continue
        if p[0].strip().lower().endswith('.rsd'): p[0] = p[0].strip()[:-4]
        if p[0].strip().lower() in seen: sys.exit('⛔ 같은 클립 두 번: %s' % p[0])
        seen.add(p[0].strip().lower())
        nm = p[0].strip().lower()
        if nm not in dur: miss.append(nm); continue
        t = re.sub('([%s]) +(?=\\S)' % re.escape(PUNCT), r'\1', p[1].strip())
        t = re.sub('[(（][\u4e00-\u9fff]+[)）]', '', t)          # 한자 병기 «선(禪)적인» → 지움(전 프로젝트 기본 규칙)
        if '\\' in t.replace('\\n', ''): sys.exit('⛔ 자막에 «\\» — 로더가 줄바꿈으로 바꾼다: %s' % nm)
        pages = [x.strip() for x in t.split('|')]
        if any(not x for x in pages): sys.exit('⛔ 빈 쪽: %s' % nm)
        out.append((nm, dur[nm][0], dur[nm][1], pages))
    if miss: print('  ⚠ dialog.rcf 에 없는 이름 %d: %s' % (len(miss), miss[:5]))
    return out


def chars():
    return ''.join(sorted({c for _, _, _, pg in load_subs() for x in pg for c in x if '가' <= c <= '힣'}))


def extra_chars():
    """한글·ASCII 밖 글자(« » … — 「 」 등) — 폰트 --extra 로"""
    return ''.join(sorted({c for _, _, _, pg in load_subs() for x in pg for c in x if ord(c) > 0x7E and not '가' <= c <= '힣'}))


def wrap(text, adv):
    """폭 WRAP 안에서 공백에서 끊기 · «\\n» 강제 줄바꿈 존중 · 두 줄이면 폭을 고르게"""
    W = lambda s: sum(adv.get(ord(c), adv.get(0x20, 6) if c == ' ' else 14) for c in s)
    lines = []
    for part in text.replace('\\n', '\n').split('\n'):
        words = part.split(' '); cur = ''
        for w in words:
            t = (cur + ' ' + w) if cur else w
            if W(t) <= WRAP or not cur: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    if len(lines) == 2 and '\n' not in text.replace('\\n', '\n'):      # 고르게
        words = text.split(' '); best = None
        for i in range(1, len(words)):
            a, b = ' '.join(words[:i]), ' '.join(words[i:])
            if W(a) <= WRAP and W(b) <= WRAP:
                sc = abs(W(a) - W(b))
                if best is None or sc < best[0]: best = (sc, [a, b])
        if best: lines = best[1]
    return lines


def page_starts(pages, sec):
    """쪽마다 나오는 시각(0.1 초) — 글자 수(공백 뺌) 비례 (GC ksub.page_starts 와 같은 규칙)"""
    n = [max(1, len(p.replace(' ', ''))) for p in pages]
    tot = float(sum(n)); out = []; acc = 0
    for k in n:
        out.append(min(511, int(round(sec * 10 * acc / tot)))); acc += k
    return out


def build_data(adv):
    """→ (문장 묶음 bytes, 찾기 표 bytes, 통계) — adv = {코드: 진행 폭} (Tt2001m__14 실제 글리프 표)"""
    subs = load_subs()
    blob = bytearray(); rows = []; over = []
    for nm, hs, sec, pages in subs:
        ts = page_starts(pages, sec)
        for pg, (txt, t) in enumerate(zip(pages, ts)):
            ln = wrap(txt, adv)
            if len(ln) > MAXLINES: over.append((nm, pg, ln))
            off = len(blob)
            s = '\n'.join(ln)
            blob += s.encode('utf-16-le') + b'\0\0'
            assert off < (1 << 20)
            rows.append((hs, pg, off | min(7, len(ln)) << 20 | t << 23))
    while len(blob) % 4: blob += b'\0'
    rows.sort(key=lambda r: (r[0], r[1]))
    tab = b''.join(struct.pack('<II', h, w) for h, pg, w in rows)
    if TABLE + len(tab) > LIMIT: sys.exit('⛔ 찾기 표가 빈 구역을 넘침 %d B' % len(tab))
    if over: print('  ⚠ %d줄 넘친 쪽(%d줄 넘음): %s' % (len(over), MAXLINES, [(a, b) for a, b, _ in over[:5]]))
    return bytes(blob), tab, dict(lines=len(subs), pages=len(rows), blob=len(blob), table=len(tab), over=len(over))


def append_block(src, blk):
    """바이블 E 칸 문자열 영역 끝(4 정렬)에 blk 를 붙이고 blen·청크 크기 고침 → (새 p3d, 붙인 위치)  (GC ksub.append_block, LE·꼬리 표식 없음)"""
    sys.path.insert(0, os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'tools'))
    import p3d, txtbible
    d = bytearray(src)
    L = [x for x in txtbible.langs(bytes(d)) if x['code'] == 'E'][0]
    coff = L['chunk']
    cid, cdsz, ccsz = struct.unpack_from('<III', d, coff)
    assert cid == 0x0001800E and cdsz == ccsz, '언어 청크가 잎이 아니다'
    blob_end = coff + ccsz
    assert bytes(d[blob_end - 64:blob_end]) == bytes(L['blob'][-64:]), '문자열 영역이 청크 끝이 아니다'
    pad = (-L['blen']) % 4
    start = L['blen'] + pad
    payload = b'\0' * pad + blk
    delta = len(payload)
    parent = [(off, csz) for depth, ccid, off, dsz, csz in p3d.walk(bytes(d), 12) if ccid == 0x0001800D and off < coff < off + csz]
    assert len(parent) == 1, parent
    d[blob_end:blob_end] = payload
    struct.pack_into('<II', d, coff + 4, cdsz + delta, ccsz + delta)
    struct.pack_into('<I', d, parent[0][0] + 8, parent[0][1] + delta)
    struct.pack_into('<I', d, 8, struct.unpack_from('<I', bytes(d), 8)[0] + delta)
    p = coff + 12; p += 1 + d[p] + 1
    n_, a_, blen_ = struct.unpack_from('<III', d, p)
    assert (n_, blen_) == (L['n'], L['blen'])
    struct.pack_into('<I', d, p + 8, L['blen'] + delta)
    L2 = [x for x in txtbible.langs(bytes(d)) if x['code'] == 'E'][0]
    assert bytes(L2['blob'][start:start + len(blk)]) == blk, '되읽기 불일치'
    diff = [i for i in range(L['n']) if txtbible.text(L2, i) != txtbible.text(L, i)]
    if diff: sys.exit('⛔ 기존 UI 문자열이 바뀌었다: %s' % diff[:10])
    return bytes(d), start


# ───────────────────────── EE 코드 ─────────────────────────
def hi(a): return ((a + 0x8000) >> 16) & 0xffff
def lo(a): return a - ((a + 0x8000) & ~0xffff)

# DATA 머리 (DATA 기준)
D_N, D_SUBOFF, D_X, D_Y, D_LINEH, D_COL, D_SHCOL, D_SHDX, D_SHDY, D_FLAGS, D_SCALE, D_GATE = range(0, 48, 4)
D_LAST, D_LANG, D_FONT, D_KEY, D_T0, D_SAVECOL, D_NDRAW, D_NFRAME, D_LASTKEY = range(0x30, 0x54, 4)
D_ONE = 0x60                    # 1.0f


REGN = {n: i for i, n in enumerate(['zero', 'at', 'v0', 'v1', 'a0', 'a1', 'a2', 'a3', 't0', 't1', 't2', 't3', 't4', 't5', 't6', 't7',
                                     's0', 's1', 's2', 's3', 's4', 's5', 's6', 's7', 't8', 't9', 'k0', 'k1', 'gp', 'sp', 'fp', 'ra'])}


def strip_comments(src):
    """keystone 은 ASCII 만 — '#' 뒤 주석(한글) 지움 + ★레지스터 이름 → 번호(O32 이름 기준).
    ⛔ keystone MIPS64 모드는 $t0~$t3 을 12~15 번(n64 이름)으로 읽는다 — 이름 그대로 넘기면 다른 레지스터가 된다."""
    import re
    out = []
    for l in src.splitlines():
        l = l.split('#', 1)[0].rstrip()
        l = re.sub(r'\$([a-z][a-z0-9]*)\b', lambda m: '$%d' % REGN[m.group(1)] if m.group(1) in REGN else m.group(0), l)
        out.append(l)
    # 숫자 지역 라벨(1: · 1f · 1b) → 고유 이름 (keystone 은 못 푼다)
    defs = {}
    for i, l in enumerate(out):
        mm = re.match(r'^(\d+):$', l.strip())
        if mm: defs.setdefault(mm.group(1), []).append(i)
    def ref(i, n, d):
        L = defs[n]
        k = [x for x in L if x > i][0] if d == 'f' else [x for x in L if x < i][-1]
        return 'L%s_%d' % (n, k)
    res = []
    for i, l in enumerate(out):
        mm = re.match(r'^(\d+):$', l.strip())
        if mm: res.append('L%s_%d:' % (mm.group(1), i)); continue
        res.append(re.sub(r'(?<=[ ,])(\d+)([fb])$', lambda m: ref(i, m.group(1), m.group(2)), l))
    return '\n'.join(res)


def asm_source(suboff):
    c = dict(DATA=DATA, TABLE=TABLE, DH=hi(DATA), DL=lo(DATA), OH=hi(OUTTAB), OL=lo(OUTTAB))
    return r'''
.set noreorder
# ── 훅 1 입구: FePage::Display 0x2f80d0 (층마다 걸린 변환을 피해 페이지 단계 — 시험 11 튜토리얼 화면 밖) ──
hook_layer:
  addiu $sp, $sp, -0x80
  sd $ra, 0($sp)
  sd $a0, 8($sp)
  sd $a1, 16($sp)
  sd $a2, 24($sp)
  sd $a3, 32($sp)
  sd $t0, 40($sp)
  sd $t1, 48($sp)
  sd $t2, 56($sp)
  bal ks_main
  sd $t3, 64($sp)
  ld $a0, 8($sp)
  ld $a1, 16($sp)
  ld $a2, 24($sp)
  ld $a3, 32($sp)
  ld $t0, 40($sp)
  ld $t1, 48($sp)
  ld $t2, 56($sp)
  ld $t3, 64($sp)
  # 원래 FePage::Display 본문 = 층 그리기 0x3138c8(this)
  jal 0x3138c8
  nop
  sd $v0, 72($sp)
  # 페이지를 다 그린 «뒤» 자막 — 마지막 페이지 뒤 = HUD 위(시험 16: HUD 밑에 깔림)
  bal ks_draw
  nop
  ld $v0, 72($sp)
  ld $ra, 0($sp)
  jr $ra
  addiu $sp, $sp, 0x80
# ── 훅 2 입구: FeText::Display 0x301dc8 — Tt2001m__14 폰트 잡기(t4~t7 만) ──
hook_text:
  lw $t4, 0xdc($a0)
  beqz $t4, 1f
  lui $t5, 0xD22A
  addiu $t5, $t5, -0x257B
  lw $t6, 8($t4)
  bne $t6, $t5, 1f
  lui $t5, 0x5F61
  addiu $t5, $t5, 0x1EFD
  lw $t6, 12($t4)
  bne $t6, $t5, 1f
  lui $t7, %(DH)d
  sw $t4, %(DL)d+0x38($t7)
1:
  addiu $sp, $sp, -0x90
  .word 0x7FB20020
  j 0x301dd0
  nop

# ── 본체 ──
ks_main:
  addiu $sp, $sp, -0x80
  sd $ra, 0($sp)
  sd $s0, 8($sp)
  sd $s1, 16($sp)
  sd $s2, 24($sp)
  sd $s3, 32($sp)
  sd $s4, 40($sp)
  sd $s5, 48($sp)
  sd $s6, 56($sp)
  swc1 $f20, 64($sp)
  swc1 $f21, 68($sp)
  swc1 $f22, 72($sp)
  lui $s0, %(DH)d
  addiu $s0, $s0, %(DL)d
  mfc0 $t0, $9
  lw $t1, 0x30($s0)
  subu $t2, $t0, $t1
  lw $t3, 0x2c($s0)
  sltu $t4, $t2, $t3
  bnez $t4, ks_out
  nop
  sw $t0, 0x30($s0)
  # 새 프레임: 지난 프레임 페이지 수 기억(0x70) · 세기 다시(0x6c) — ks_draw 는 «마지막 페이지»에서만 그림
  lw $t5, 0x6c($s0)
  sw $t5, 0x70($s0)
  sw $zero, 0x6c($s0)
  # 경과 시간 누적(0.1 초 단위) — EE Count 는 32비트라 14.6 초마다 돈다(시험 13: 20 초 대사가 1쪽으로 되돌아감)
  lui $t3, 0x1000
  sltu $t4, $t2, $t3
  beqz $t4, 13f
  nop
  lw $t5, 0x54($s0)
  addu $t5, $t5, $t2
  lw $t6, 0x58($s0)
  lui $t3, 0x01C2
14:
  sltu $t4, $t5, $t3
  bnez $t4, 15f
  nop
  subu $t5, $t5, $t3
  b 14b
  addiu $t6, $t6, 1
15:
  sw $t5, 0x54($s0)
  sw $t6, 0x58($s0)
13:
  lw $t1, 0x4c($s0)
  addiu $t1, $t1, 1
  sw $t1, 0x4c($s0)
  # 재생기 목록
  lui $t0, 0x43
  lw $s1, -0x2ef8($t0)
  move $s2, $zero
scan:
  beqz $s1, scanned
  nop
  lw $t0, 0($s1)
  lui $t1, 0x47
  addiu $t1, $t1, 0x4600
  bne $t0, $t1, nextp
  nop
  lw $t0, 0x44($s1)
  addiu $t1, $zero, 4
  bne $t0, $t1, nextp
  nop
  lw $t0, 0x5c($s1)
  beqz $t0, nextp
  nop
  lw $t0, 8($t0)
  beqz $t0, nextp
  nop
  lw $a0, 0($t0)
  bal lookup
  nop
  bnez $v0, scanned
  move $s2, $v0
nextp:
  lw $s1, 4($s1)
  b scan
  nop
scanned:
  beqz $s2, ks_none
  nop
  # 열쇠가 바뀌었으면 경과 시간 0 부터
  lw $a0, 0($s2)
  lw $t1, 0x3c($s0)
  beq $a0, $t1, 2f
  nop
  sw $a0, 0x3c($s0)
  sw $zero, 0x54($s0)
  sw $zero, 0x58($s0)
2:
  lw $t4, 0x58($s0)
  # 같은 열쇠의 다음 쪽들: 시작 시각 <= 지난 시간이면 넘김
3:
  lw $t5, 8($s2)
  bne $t5, $a0, 4f
  nop
  lw $t6, 12($s2)
  srl $t6, $t6, 23
  sltu $t7, $t4, $t6
  bnez $t7, 4f
  nop
  addiu $s2, $s2, 8
  b 3b
  nop
4:
  # 언어 객체 → 문자열
  bal getlang
  nop
  beqz $v0, ks_clear
  nop
  lw $t0, 4($s2)
  lui $t1, 0x000F
  ori $t1, $t1, 0xFFFF
  and $t2, $t0, $t1
  lw $t3, 4($s0)
  addu $t2, $t2, $t3
  addu $s3, $v0, $t2
  srl $s4, $t0, 20
  andi $s4, $s4, 7
  lw $s5, 0x38($s0)
  beqz $s5, ks_clear
  nop
  # 폰트가 아직 살아 있나(vptr·이름 해시)
  lw $t0, 0($s5)
  lui $t1, 0x49
  addiu $t1, $t1, -0x2E10
  bne $t0, $t1, badfont
  nop
  lw $t0, 8($s5)
  lui $t1, 0xD22A
  addiu $t1, $t1, -0x257B
  bne $t0, $t1, badfont
  nop
  # 그릴 것만 기억(그리기는 ks_draw 가 페이지마다)
  sw $s3, 0x64($s0)
  b ks_out
  sw $s4, 0x68($s0)
badfont:
  sw $zero, 0x38($s0)
ks_clear:
  b ks_out
  sw $zero, 0x64($s0)
ks_none:
  sw $zero, 0x3c($s0)
  sw $zero, 0x64($s0)
ks_out:
  ld $ra, 0($sp)
  ld $s0, 8($sp)
  ld $s1, 16($sp)
  ld $s2, 24($sp)
  ld $s3, 32($sp)
  ld $s4, 40($sp)
  ld $s5, 48($sp)
  ld $s6, 56($sp)
  lwc1 $f20, 64($sp)
  lwc1 $f21, 68($sp)
  lwc1 $f22, 72($sp)
  jr $ra
  addiu $sp, $sp, 0x80

# ── 그리기: 페이지마다(FePage 끝) · 기억한 문자열(0x64)·줄 수(0x68) ──
ks_draw:
  addiu $sp, $sp, -0x80
  sd $ra, 0($sp)
  sd $s0, 8($sp)
  sd $s1, 16($sp)
  sd $s2, 24($sp)
  sd $s3, 32($sp)
  sd $s4, 40($sp)
  sd $s5, 48($sp)
  sd $s6, 56($sp)
  swc1 $f20, 64($sp)
  swc1 $f21, 68($sp)
  swc1 $f22, 72($sp)
  lui $s0, %(DH)d
  addiu $s0, $s0, %(DL)d
  # ★ 한 프레임에 한 번만(12-14 시험 35 하스피 «선이 비뚤비뚤»): 페이지마다 불려 같은 자막을 여러 번 겹쳐 그림
  #   → 반투명 가장자리가 겹쳐 진해져 획이 굵고 들쭉날쭉·그림자 새까맣게. 지난 프레임의 마지막 페이지 번호일 때만 그림(HUD 위 유지).
  lw $t0, 0x6c($s0)
  addiu $t0, $t0, 1
  sw $t0, 0x6c($s0)
  lw $t1, 0x70($s0)
  bne $t0, $t1, kd_out
  nop
  lw $s3, 0x64($s0)
  beqz $s3, kd_out
  nop
  lw $s4, 0x68($s0)
  lw $s5, 0x38($s0)
  beqz $s5, kd_out
  nop
  lw $t0, 0($s5)
  lui $t1, 0x49
  addiu $t1, $t1, -0x2E10
  bne $t0, $t1, kd_out
  nop
  lw $t0, 8($s5)
  lui $t1, 0xD22A
  addiu $t1, $t1, -0x257B
  bne $t0, $t1, kd_out
  nop
  # ── 그리기 ──
  lui $t0, 0x43
  lw $s6, 0x38e8($t0)
  beqz $s6, kd_out
  nop
  bal rc_push
  nop
  lw $t0, 0x24($s5)
  sw $t0, 0x44($s0)
  # 배율: app=0x30a218() · app 칸 0xb0 → f0 · scale(ctx, SCALE/f0, SCALE/f0, 1)
  # 배율 먼저: app=0x30a218() · app 칸 0xb0 → s · scale(ctx, SCALE/s, SCALE/s, 1)
  # ⛔ Scrooby 화면 기준은 −0.5~0.5 정규화 3D 공간(FeScreen 0x2fe940) — 배율 전에 옮기면 화면 밖(시험 11)
  jal 0x30a218
  nop
  lw $t1, 0($v0)
  lh $t2, 0xb0($t1)
  lw $t9, 0xb4($t1)
  jalr $t9
  addu $a0, $v0, $t2
  lwc1 $f1, 0x28($s0)
  div.s $f12, $f1, $f0
  mov.s $f13, $f12
  lwc1 $f14, 0x60($s0)
  jal 0x329830
  move $a0, $s6
  # 배율 뒤 공간(폰트 단위, 왼쪽 아래 0, 화면 폭 ≈ 498) — X, Y + (줄수-1)*LINEH
  addiu $t0, $s4, -1
  mtc1 $t0, $f2
  cvt.s.w $f2, $f2
  lwc1 $f3, 0x10($s0)
  mul.s $f2, $f2, $f3
  lwc1 $f12, 0x08($s0)
  lwc1 $f13, 0x0c($s0)
  add.s $f13, $f13, $f2
  mtc1 $zero, $f14
  jal 0x329800
  move $a0, $s6
  # 테두리: 검은 글자를 여덟 방향으로(표 OUTTAB)
  lw $a1, 0x18($s0)
  bal setcol
  nop
  lui $s2, %(OH)d
  addiu $s2, $s2, %(OL)d
  addiu $s1, $zero, 8
kd_ring:
  bal rc_push
  nop
  lwc1 $f12, 0($s2)
  lwc1 $f13, 4($s2)
  mtc1 $zero, $f14
  jal 0x329800
  move $a0, $s6
  bal dtext
  nop
  bal rc_pop
  nop
  addiu $s1, $s1, -1
  bnez $s1, kd_ring
  addiu $s2, $s2, 8
  # 본문
  lw $a1, 0x14($s0)
  bal setcol
  nop
  bal dtext
  nop
  lw $t0, 0x44($s0)
  sw $t0, 0x24($s5)
  bal rc_pop
  nop
  lw $t0, 0x48($s0)
  addiu $t0, $t0, 1
  b kd_out
  sw $t0, 0x48($s0)
kd_out:
  ld $ra, 0($sp)
  ld $s0, 8($sp)
  ld $s1, 16($sp)
  ld $s2, 24($sp)
  ld $s3, 32($sp)
  ld $s4, 40($sp)
  ld $s5, 48($sp)
  ld $s6, 56($sp)
  lwc1 $f20, 64($sp)
  lwc1 $f21, 68($sp)
  lwc1 $f22, 72($sp)
  jr $ra
  addiu $sp, $sp, 0x80

# rc 칸 호출: rc = *ctx(s6) · 표 = *(rc+8) · a0 = rc + delta
rc_push:
  addiu $t8, $zero, 0x80
  b rc_call
  nop
rc_pop:
  addiu $t8, $zero, 0x88
rc_call:
  addiu $sp, $sp, -0x10
  sd $ra, 0($sp)
  lw $t0, 0($s6)
  lw $t1, 8($t0)
  addu $t1, $t1, $t8
  lh $t2, 0($t1)
  lw $t9, 4($t1)
  addu $a0, $t0, $t2
  jalr $t9
  move $a1, $zero
  ld $ra, 0($sp)
  jr $ra
  addiu $sp, $sp, 0x10

# 폰트 칸 0x70 SetColour(a1)
setcol:
  addiu $sp, $sp, -0x10
  sd $ra, 0($sp)
  lw $t1, 0($s5)
  lh $t2, 0x70($t1)
  lw $t9, 0x74($t1)
  jalr $t9
  addu $a0, $s5, $t2
  ld $ra, 0($sp)
  jr $ra
  addiu $sp, $sp, 0x10

# 폰트 칸 0x50 DisplayText(s3, FLAGS)
dtext:
  addiu $sp, $sp, -0x10
  sd $ra, 0($sp)
  lw $t1, 0($s5)
  lh $t2, 0x50($t1)
  lw $t9, 0x54($t1)
  move $a1, $s3
  lw $a2, 0x24($s0)
  jalr $t9
  addu $a0, $s5, $t2
  ld $ra, 0($sp)
  jr $ra
  addiu $sp, $sp, 0x10

# 표에서 열쇠(a0)의 «첫 쪽» 찾기 — 하한 이분 탐색 · 잎 함수(t0~t7, v0)
lookup:
  lw $t1, 0($s0)
  lui $t0, %(DH)d
  addiu $t0, $t0, %(DL)d+0x80
  move $t2, $zero
  move $t3, $t1
5:
  sltu $t4, $t2, $t3
  beqz $t4, 6f
  nop
  addu $t5, $t2, $t3
  srl $t5, $t5, 1
  sll $t6, $t5, 3
  addu $t6, $t6, $t0
  lw $t7, 0($t6)
  sltu $t4, $t7, $a0
  beqz $t4, 7f
  nop
  b 5b
  addiu $t2, $t5, 1
7:
  b 5b
  move $t3, $t5
6:
  sltu $t4, $t2, $t1
  beqz $t4, 8f
  sll $t6, $t2, 3
  addu $t6, $t6, $t0
  lw $t7, 0($t6)
  bne $t7, $a0, 8f
  nop
  jr $ra
  move $v0, $t6
8:
  jr $ra
  move $v0, $zero

# 언어 객체(E) 문자열 영역 — 기억한 것 검사, 아니면 상주 힙(3번)에서 vptr 0x488c00 찾기 · 잎 함수
getlang:
  lw $t0, 0x34($s0)
  beqz $t0, 9f
  nop
  lw $t1, 0($t0)
  lui $t2, 0x49
  addiu $t2, $t2, -0x7400
  bne $t1, $t2, 9f
  nop
  lw $t1, 0x10($t0)
  addiu $t2, $zero, 0x45
  bne $t1, $t2, 9f
  nop
  lw $t1, 0x18($t0)
  lw $t3, 4($s0)
  sltu $t4, $t3, $t1
  beqz $t4, 9f
  nop
  jr $ra
  lw $v0, 0x28($t0)
9:
  sw $zero, 0x34($s0)
  lui $t0, 0x43
  lw $t0, -0x6994($t0)
  beqz $t0, 11f
  nop
  lw $t1, 0x10($t0)
  lw $t3, 0x18($t0)
  srl $t1, $t1, 2
  sll $t1, $t1, 2
  lui $t2, 0x49
  addiu $t2, $t2, -0x7400
10:
  sltu $t4, $t1, $t3
  beqz $t4, 11f
  nop
  lw $t5, 0($t1)
  bne $t5, $t2, 12f
  nop
  lw $t5, 0x10($t1)
  addiu $t6, $zero, 0x45
  bne $t5, $t6, 12f
  nop
  lw $t5, 0x18($t1)
  lw $t6, 4($s0)
  sltu $t7, $t6, $t5
  beqz $t7, 12f
  nop
  sw $t1, 0x34($s0)
  jr $ra
  lw $v0, 0x28($t1)
12:
  b 10b
  addiu $t1, $t1, 4
11:
  jr $ra
  move $v0, $zero
''' % c


def assemble(suboff):
    """⛔ keystone 은 기호로 쓴 jal 을 때때로 «ld $t9, %got($gp); jalr» 로 펼친다(시험 15 부팅 불가, PC 0x004c0045)
    → 내부 호출은 bal 만 · 결과에 $gp 기준 ld/lw 가 있으면 실패 · 두 번 어셈블해 같아야 통과"""
    import keystone
    outs = []
    for _ in range(2):
        ks = keystone.Ks(keystone.KS_ARCH_MIPS, keystone.KS_MODE_MIPS64 | keystone.KS_MODE_LITTLE_ENDIAN)
        enc, n = ks.asm(strip_comments(asm_source(suboff)), CODE)
        outs.append(bytes(enc))
    code = outs[0]
    if outs[0] != outs[1]: sys.exit('⛔ 어셈블 결과가 매번 다름')
    for k in range(0, len(code), 4):
        w = struct.unpack_from('<I', code, k)[0]
        if (w >> 26) in (0x37, 0x23) and (w >> 21) & 31 == 28: sys.exit('⛔ $gp 기준 읽기(GOT 펼침) 0x%X' % (CODE + k))
        if (w >> 26) == 3:   # jal — 절대 주소만 허용(게임 함수), 우리 코드 안으로 jal 금지
            t = (w & 0x3ffffff) << 2
            if CODE <= t < DATA: sys.exit('⛔ 내부 jal 0x%X — bal 로' % t)
    if CODE + len(code) > OUTTAB: sys.exit('⛔ 코드가 방향 표 자리를 넘침 %d B' % len(code))
    return code


def labels():
    """훅이 뛸 자리 — hook_layer = CODE, hook_text = 어셈블 결과에서 첫 명령(lw $12, 0xdc($4) = 0x8C8C00DC)을 찾음"""
    code = assemble(0)
    i = code.find(struct.pack('<I', 0x8C8C00DC))
    assert i > 0 and i % 4 == 0 and code.count(struct.pack('<I', 0x8C8C00DC)) == 1
    return CODE, CODE + i


def data_head(n, suboff):
    h = bytearray(0x80)
    struct.pack_into('<II', h, D_N, n, suboff)
    struct.pack_into('<fff', h, D_X, X, Y, LINEH)
    struct.pack_into('<II', h, D_COL, COLOR, SHCOLOR)
    struct.pack_into('<ff', h, D_SHDX, SHDX, SHDY)
    struct.pack_into('<I', h, D_FLAGS, FLAGS)
    struct.pack_into('<f', h, D_SCALE, SCALE)
    struct.pack_into('<I', h, D_GATE, GATE_TICKS)
    struct.pack_into('<f', h, D_ONE, 1.0)
    return bytes(h)


def j(t): return struct.pack('<II', 0x08000000 | ((t >> 2) & 0x3ffffff), 0)


def elf_patches(elf, tab, suboff):
    """[(파일 위치, 원래 바이트, 새 바이트)] — 원래 바이트는 빌더가 ISO 에서 대조"""
    code = assemble(suboff)
    e_layer, e_text = labels()
    blk = data_head(len(tab) // 8, suboff) + tab
    out = []
    ring = b''.join(struct.pack('<ff', x, y) for x, y in OUTLINE); assert len(ring) == 64 and OUTTAB + 64 <= DATA
    for va, data in ((CODE, code), (OUTTAB, ring), (DATA, blk)):
        fo = va - ELF_DELTA
        assert elf[fo:fo + len(data)] == bytes(len(data)), '빈 구역이 0 이 아님 0x%X' % va
        out.append((fo, bytes(len(data)), data))
    for site, orig, ent in ((0x2f80d0, 'f0ffbd270000bf7f', e_layer), (0x301dc8, '70ffbd272000b27f', e_text)):
        fo = site - ELF_DELTA
        assert elf[fo:fo + 8].hex() == orig, '훅 자리 원래 명령 다름 0x%X' % site
        out.append((fo, bytes.fromhex(orig), j(ent)))
    return out


if __name__ == '__main__':
    if sys.argv[1] == 'asm':
        c = assemble(0); print('코드 %d B · 입구 %s' % (len(c), [hex(x) for x in labels()]))
    elif sys.argv[1] == 'stat':
        s = load_subs(); print(len(s), '줄 · 한글', len(chars()), '자')
