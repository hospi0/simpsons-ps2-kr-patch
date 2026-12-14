# -*- coding: utf-8 -*-
r"""동영상 자막 시간 맞추기 (2026-12-14, docs §23) — GC v0.9 SRT(게임큐브 판 시간) → PS2 동영상 시간
PS2 와 GC 동영상은 편집이 조금 다르다(fmv5 PS2 −2.4초, fmv2 +0.8초…) → 소리 포락선을 구간별로 맞대어
SRT 줄마다 «GC 시각 → PS2 시각» 차이를 잰다.
  PS2 소리: rmvps212 머리 +0x1C 위치의 RSD4VAG(2채널 48 kHz, 0x800 뒤 SPU ADPCM, 채널 사이 엮음 16 B 가정)
  GC 소리: ../simpsons-kr-patch/work/movies/src/<이름>.rmv(Bink) → ffmpeg
  python tools/movsync.py <이름>     → 줄마다 차이 출력
"""
import os, re, struct, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
GCM = os.path.join(os.path.dirname(ROOT), 'simpsons-kr-patch', 'work', 'movies')
FF = 'C:/claude/utils/ffmpeg-9.0.1-essentials_build/bin/ffmpeg.exe'
ENV_HZ = 100
F = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def spu(b):
    """블러드 오멘 tools/fag_dump.spu 와 같은 SPU ADPCM 풀기(끝 표식에서 멈추지 않음)"""
    out = np.empty(len(b) // 16 * 28, np.int32); s1 = s2 = 0; k = 0
    for i in range(0, len(b) - 15, 16):
        sh, fl = b[i] & 15, min(b[i] >> 4, 4); f0, f1 = F[fl]
        for j in range(28):
            n = (b[i + 2 + j // 2] >> (4 * (j & 1))) & 15
            if n >= 8: n -= 16
            v = ((n << 12) >> sh) + ((s1 * f0 + s2 * f1 + 32) >> 6)
            v = -32768 if v < -32768 else 32767 if v > 32767 else v
            out[k] = v; k += 1; s2, s1 = s1, v
    return out[:k]


def ps2_audio(rmv, il=16):
    h = struct.unpack_from('<I', rmv, 0x1C)[0]
    r = rmv[h:]
    assert r[:8] == b'RSD4VAG ', r[:8]
    ch, bits, rate = struct.unpack_from('<III', r, 8)
    body = r[0x800:]
    left = b''.join(body[i:i + il] for i in range(0, len(body), il * ch))
    return spu(left), rate


def env(x, rate):
    x = np.abs(x.astype(np.float64)); n = rate // ENV_HZ
    e = x[:len(x) // n * n].reshape(-1, n).mean(1)
    return np.log1p(e)


def gc_audio(name):
    p = subprocess.run([FF, '-v', 'error', '-i', os.path.join(GCM, 'src', name + '.rmv'), '-vn', '-ac', '1', '-ar', '48000', '-f', 's16le', '-'],
                       capture_output=True).stdout
    return np.frombuffer(p, '<i2').astype(np.int32), 48000


def best_lag(a, b, maxlag):
    """a(PS2) 와 b(GC 조각) 상관 최대인 a 쪽 시작 위치"""
    best = (-1e18, 0)
    for lag in range(-maxlag, maxlag + 1):
        s = lag
        if s < 0 or s + len(b) > len(a): continue
        x = a[s:s + len(b)]; c = np.corrcoef(x, b)[0, 1] if x.std() > 0 and b.std() > 0 else -1
        if c > best[0]: best = (c, lag)
    return best


def srt(name):
    t = open(os.path.join(GCM, 'subs', name + '.srt'), encoding='utf-8').read()
    out = []
    for blk in re.split(r'\n\s*\n', t.strip()):
        L = blk.strip().splitlines()
        m = re.match(r'(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)', L[1])
        g = [int(x) for x in m.groups()]
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000; b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        out.append((a, b, '\n'.join(L[2:])))
    return out


def sync(name, rmv):
    pa, pr = ps2_audio(rmv); ga, gr = gc_audio(name)
    pe, ge = env(pa, pr), env(ga, gr)
    res = []
    for a, b, txt in srt(name):
        s0 = int(a * ENV_HZ); s1 = max(s0 + 150, int(b * ENV_HZ))      # 그 줄 구간(최소 1.5초) 소리 포락선
        seg = ge[s0:s1]
        c, lag = best_lag(pe, seg, 0)  if False else (None, None)
        best = (-1e18, 0)
        for d in range(-400, 401):                                       # ±4초 찾기
            s = s0 + d
            if s < 0 or s + len(seg) > len(pe): continue
            x = pe[s:s + len(seg)]
            if x.std() == 0 or seg.std() == 0: continue
            cc = np.corrcoef(x, seg)[0, 1]
            if cc > best[0]: best = (cc, d)
        res.append((a, b, best[1] / ENV_HZ, best[0], txt))
    return res, len(pa) / pr, len(ga) / gr


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0, HERE); import rcf
    nm = sys.argv[1]
    rmv = rcf.read('ART', 'movies\\%s.rmv' % nm.lower())
    res, lp, lg = sync(nm, rmv)
    print('%s PS2 소리 %.2f초 · GC %.2f초' % (nm, lp, lg))
    for a, b, d, c, t in res: print('%7.2f→%7.2f  차이 %+5.2f  상관 %.2f  %s' % (a, b, d, c, t.replace('\n', ' ')[:30]))
