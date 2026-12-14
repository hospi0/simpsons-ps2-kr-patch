# -*- coding: utf-8 -*-
"""P3D 청크 트리 검사 — 머리 12 B 부터 자식들의 chunkSize 합이 부모와 맞는지 끝까지(2026-12-13).
   ⚠ GC p3d.walk 가 오프셋 12 부터 봐서 «파일 머리 크기 칸» 오류를 못 잡은 일이 있어, 파일 머리부터 따로 본다."""
import struct


def check_tree(d, name=''):
    assert d[:4] == b'P3D\xff' and struct.unpack_from('<I', d, 8)[0] == len(d), (name, '파일 머리')

    def walk(a, b, depth):
        p = a
        while p < b:
            cid, dsz, csz = struct.unpack_from('<III', d, p)
            assert 12 <= dsz <= csz and p + csz <= b, (name, hex(p), hex(cid), dsz, csz, b)
            if csz > dsz: walk(p + dsz, p + csz, depth + 1)
            p += csz
        assert p == b, (name, hex(p), hex(b))
    walk(12, len(d), 0)
