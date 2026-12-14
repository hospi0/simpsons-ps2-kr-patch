# -*- coding: utf-8 -*-
r"""동영상 자막 굽기 (PS2, 2026-12-14, docs §23) — GC v0.9 SRT(../simpsons-kr-patch/work/movies/subs) 를 PS2 rmvps212 에 굽는다.

rmvps212 = 머리 0x800(+8 폭·높이 u16 · +0xC 프레임 수 · +0x10 파일 크기 · +0x14 2048 · +0x18 1 · +0x1C 소리 시작(0x800 정렬)
           · +0x5C 소리 크기 · +0x9C 3000 = 30 fps) → 0x800~ IPU 한 줄기(끝 00 00 01 B0 / 00 00 01 B1) → 0xAD 채움 → RSD4VAG 소리.
절차: 영상 → «ipum» 머리 붙여 ffmpeg 로 풀기(-r 30, PS2 프레임 n = n/30 초 — 소리는 GC 와 시간 완전 일치, tools/movsync.py)
      → GC 와 같은 자막 모양으로 굽기 → 인트라 전용 MPEG-2 → IPUenc -mode1(가로줄 순 ⛔ -mode2 는 «풀 때 섞고 쌀 때 되돌리는» 짝이라 왕복만 맞음)
      → 영상 크기가 원본 이하가 되는 첫 화질 값(q) → 상자 다시 짜기(소리·머리 그대로, 소리 위치·파일 크기만 고침)
  python tools/movie_ps2.py [이름…]     → work/movies/out/<이름>.rmv (+ 검산: 프레임 수·풀림)
"""
import hashlib, os, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
FF = 'C:/claude/utils/ffmpeg-9.0.1-essentials_build/bin/ffmpeg.exe'
IPUENC = 'C:/claude/utils/ext/ipuenc_bin/IPUenc5.exe'
SUBS = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'work', 'movies', 'subs')
WORK = os.path.join(ROOT, 'work', 'movies')
OUT = os.path.join(WORK, 'out')
MOVIES = ['fmv1a', 'fmv2', 'fmv3', 'fmv4', 'fmv5', 'fmv6', 'fmv7']     # GC SRT 있는 7편(fmv8 은 GC 도 자막 없음)
SRTNAME = {'fmv1a': 'fmv1A'}
STYLE = ('FontName=NanumGothic,FontSize=17,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,'
         'BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=14')        # GC movsub.py 와 같음
QS = [11, 12, 13, 14, 15, 16, 18, 20]


def split(rmv):
    assert rmv[:8] == b'rmvps212'
    nfr = struct.unpack_from('<I', rmv, 0xC)[0]; a = struct.unpack_from('<I', rmv, 0x1C)[0]; asz = struct.unpack_from('<I', rmv, 0x5C)[0]
    vid = rmv[0x800:a].rstrip(b'\xad')
    assert vid.endswith(b'\x00\x00\x01\xb0\x00\x00\x01\xb1'), vid[-8:]
    assert a + asz == len(rmv)
    return rmv[:0x800], vid, rmv[a:], nfr


def ipum(vid, nfr, w=640, h=448):
    return b'ipum' + struct.pack('<IHHI', len(vid) + 16, w, h, nfr) + vid


def build(name, rmv):
    head, vid, aud, nfr = split(rmv)
    os.makedirs(OUT, exist_ok=True)
    srt = os.path.join(SUBS, SRTNAME.get(name, name) + '.srt')
    key = hashlib.md5(rmv[:0x800] + open(srt, 'rb').read() + STYLE.encode()).hexdigest()[:10]
    cache = os.path.join(OUT, '%s_%s.rmv' % (name, key))
    if os.path.exists(cache): return open(cache, 'rb').read()
    src = os.path.join(WORK, name + '.ipu'); open(src, 'wb').write(ipum(vid, nfr))
    import shutil
    shutil.copy(srt, os.path.join(WORK, name + '.srt'))
    if not os.path.exists(os.path.join(WORK, 'NanumGothicBold.ttf')): shutil.copy(os.path.join(SUBS, 'NanumGothicBold.ttf'), WORK)
    vf = "subtitles=%s.srt:fontsdir=.:force_style='%s'" % (name, STYLE)
    for q in QS:
        m2v = os.path.join(WORK, '%s_q%d.m2v' % (name, q)); ipu = m2v[:-4] + '.ipu'
        subprocess.run([FF, '-hide_banner', '-loglevel', 'error', '-y', '-r', '30', '-i', name + '.ipu', '-vf', vf, '-frames:v', str(nfr),
                        '-c:v', 'mpeg2video', '-g', '1', '-bf', '0', '-q:v', str(q), '-pix_fmt', 'yuv420p', '-an', '-f', 'mpeg2video', m2v],
                       cwd=WORK, check=True)
        subprocess.run([IPUENC, '-encode', '-mode1', m2v, ipu], cwd=WORK, check=True, capture_output=True)
        d = open(ipu, 'rb').read(); os.remove(m2v)
        assert d[:4] == b'ipum' and struct.unpack_from('<I', d, 12)[0] == nfr, (d[:16].hex(), nfr)
        nv = d[16:]
        print('  %s q%d 영상 %d B (원본 %d)' % (name, q, len(nv), len(vid)))
        os.remove(ipu)
        if len(nv) <= len(vid): break
    else:
        sys.exit('⛔ %s 원본 크기 이하로 못 줄임' % name)
    body = nv + b'\xad' * ((-(0x800 + len(nv))) % 0x800)
    a = 0x800 + len(body)
    h = bytearray(head)
    struct.pack_into('<I', h, 0x1C, a); struct.pack_into('<I', h, 0x10, a + len(aud))
    out = bytes(h) + body + aud
    # 검산: 다시 나눠 풀면 프레임 수가 같아야
    _, v2, a2, n2 = split(out); assert a2 == aud and n2 == nfr and v2 == nv
    chk = os.path.join(WORK, name + '_chk.ipu'); open(chk, 'wb').write(ipum(v2, n2))
    r = subprocess.run([FF, '-hide_banner', '-i', chk, '-f', 'null', '-'], capture_output=True, text=True)
    import re
    fr = [int(x) for x in re.findall(r'frame=\s*(\d+)', r.stderr)]
    os.remove(chk); os.remove(src)
    assert fr and fr[-1] == nfr, ('풀린 프레임 수 다름', fr[-1:], nfr)
    open(cache, 'wb').write(out)
    print('  %s ✅ %d → %d B · %d 프레임 q%d' % (name, len(rmv), len(out), nfr, q))
    return out


def build_all(raw_get):
    """{RCF 이름: 새 rmv 바이트}"""
    return {'movies\\%s.rmv' % n: build(n, raw_get('movies\\%s.rmv' % n)) for n in MOVIES}


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    import rcf
    for n in (sys.argv[1:] or MOVIES): build(n, rcf.read('ART', 'movies\\%s.rmv' % n))
