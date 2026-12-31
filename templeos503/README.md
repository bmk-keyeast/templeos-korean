# TempleOS-Korean V5.03

테리 데이비스의 마지막 배포판 **TempleOS 5.03** 을 그대로 두고, 한글만 읽고 쓸 수 있게
덧붙인 판입니다. 화면은 원본 그대로 640×480 / 16색이고, 커널은 줄 높이(`FONT_HEIGHT`)만 고쳤습니다.

| | |
|---|---|
| 베이스 | `TempleOS.ISO` (templeos.org, 17,350,656 B, md5 `2facf5d7cfa08de4c47aede4a64cfb44`) |
| 소스 기준 | 위 ISO 안의 소스 |
| 이름 | `TempleOS-Korean` / 언어 이름 `HolyC` 유지 |
| 문자 | ASCII·CP437 = 원본 8×8 폰트, 한글 = 달무리 8×8 (`FontKR`), 인코딩 CP949 |

## 어떻게 들어갔나

한글 처리는 부팅할 때 JIT로 컴파일되는 `/Adam` 아래에 넣었습니다. 커널은 줄 높이와
USB(RAM 디스크) 부팅 설정 때문에 다시 빌드합니다.

- `Adam/Gr/GrGlbls.HC` — `CGrGlbls` 에 `U16 *text_kr` 추가 (셀당 글리프 번호+1)
- `Adam/Gr/GrInitB.HC` — `gr.text_kr` 할당
- `Adam/Gr/GrScrn.HC` — `GrPutKRCell()` 추가, `GrUpdateTextFG` 디스패치
- `Adam/DolDoc/DocRecalc.HC` — `TextLenStr` → `TextLenStrKR`
- `Adam/FontKR.HC`, `Adam/KRText.HC`, `Adam/FontKR.DAT` — 새 파일
- `Adam/MakeAdam.HC` — `FontKR` 는 `Gr/MakeGr` 앞, `KRText` 는 뒤
- `StartOS.HC` — `FontKRLoad;`
- `HomeSys.HC`, `Adam/ADefine.HC`, `Doc/Start.DD` — 이름/배너

한글 셀은 `gr.text_base[]` 에 매직 문자 `0x01`, `gr.text_kr[]` 에 글리프 번호를 넣고
`GrUpdateTextFG` 가 그 셀만 `GrPutKRCell()` 로 보냅니다. CP949 한 글자는 2바이트라
셀 2칸을 차지하고, 글리프는 앞 칸에 그립니다(둘째 칸은 공백으로 지웁니다).

## 줄 높이 (글자 겹침 수정)

한글 글리프는 8×8을 꽉 채우므로 원본의 8px 줄 높이에서는 위아래 글자가 붙는다.
글자를 깎지 않고 `FONT_HEIGHT` 를 10으로 늘렸다(640×480, 60줄 → 48줄).
글리프는 1~8번 줄, 밑줄은 9번 줄에 그린다. 고친 곳은 전부 `line_pitch.py` 에 있다.

## USB 부팅

TempleOS에는 USB 드라이버가 없다. `usbboot.S` 가 BIOS로 이미지를 전부 RAM에 올리고
커널은 `B:` RAM 디스크(64MB)로 부팅한다. **끄면 변경 내용은 사라진다.**

## 다시 빌드하려면 (root 불필요, 약 15초)

```bash
B="python3 build.py --iso TempleOS.ISO --ko ko.json --work /tmp/w"
$B prep && $B kernel && $B usb     # /tmp/w/TempleOS-Korean-503-x61-usb.img
```

소스는 ISO에서 직접 푼다. GitHub 사본(`cia-foundation/TempleOS`)은 `\r\n`, `0x05`, `0x1F`
바이트가 바뀌어 있어 메뉴와 게임의 그림이 깨지므로 쓰지 않는다.
`stage1.sh`, `stage2.sh`, `integrate.sh`, `repatch.sh` 는 예전 WSL용 절차다.

## 번역 범위

- 부팅 화면에 바로 보이는 것만 번역했습니다.
  `Doc/Start.DD`, `Doc/Tips.DD`(74개 팁), `Doc/Customize.DD`, `Doc/StandBy.DD`,
  `Doc/HelpIndex.DD`, `PersonalMenu.DD`, `Once.HC`, `HomeSys.HC` 등 138개 파일.
- 나머지 문서는 원본 그대로 둡니다. ZealOS 판과 같은 방침입니다.
- 커널 내부 문자열(`Directory of ...`, `AutoComplete is in standby mode`, `MENU`)은
  `Kernel.BIN.C` 안에 있어 번역하지 않았습니다.

## 알려진 한계

- CP949 2바이트 = 셀 2칸이라 한글이 좌우로 벌어져 보입니다(ZealOS 판과 동일).
- 게임은 원본 그대로 들어 있습니다. 네트워크는 없습니다(원본 5.03과 같음).
- QEMU에서만 시험했고, 실제 X61에서는 아직 확인하지 못했습니다.

## 파일

- `templates/FontKR.DAT` — 달무리 8×8, `KRF1` 헤더 + CP949 코드표 + U64 글리프
- `templates/KRText.ZC` — `TextCharKR` / `TextLenStrKR`
- `templates/FontKR.ZC` — 폰트 로더
- `docs/` — 번역된 DolDoc 원본 (CP949)
- `ko503.json` — 부팅 스크립트용 문자열 맵
