# 심슨 히트 앤 런 (PS2 북미판 SLUS-20624) 한글 패치

> **내려받기:** 릴리즈 페이지 — 최신 v0.91. 적용 방법·원본 MD5 는 패치 묶음의 readme 에 있습니다.
>
> 이 저장소에는 도구·번역 텍스트·작업 문서만 있습니다(ROM·빌드 결과물 없음).
> 번역·그림 상당수는 게임큐브판([hospi0/simpsons-kr-patch](https://github.com/hospi0/simpsons-kr-patch)) 것을 옮겨 썼고, 훅은 PS2 용으로 새로 짰습니다.

## v0.91

- 음성 자막을 흰 글자에 검은 테두리로 — 검은 글자를 여덟 방향으로 깔고 흰 글자(`tools/ksub_ps2.py`)

## v0.9

- 화면 글 전체 한글(바이블 + 폰트 다시 굽기, `tools/build.py`)
- 로딩 화면 신문 7장(`tools/news_port.py`)
- 음성 자막 3,870줄 — 소리 재생기 훅 + 게임 폰트로 직접 그리기(`tools/ksub_ps2.py`)
- 튜토리얼 상자 — 아이콘 사이 글자 덩어리를 통그림으로(`tools/tut_ps2.py`)
- 동영상 자막 7편 굽기(IPU 재인코딩, `tools/movie_ps2.py`)
- 게임 중 작은 글씨 폰트 고해상도(`tools/font_hires.py`)
- 작업 기록: `docs/00_초기조사.md`
