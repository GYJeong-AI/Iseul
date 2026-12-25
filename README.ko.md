[![English](docs/images/language-en-idle.svg)](README.md) [![한국어](docs/images/language-ko-active.svg)](README.ko.md) [![日本語](docs/images/language-ja-idle.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-idle.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> 이슬(Iseul) — macOS·iOS GNOME 테마

리눅스 바탕화면에서 달력과 할 일, 날씨를 한눈에 확인하세요. 7가지 위젯 중 필요한 것만 골라 원하는 자리에 놓고, 클래식과 리퀴드 글래스 테마를 비교해 보세요.

[설치](#설치) · [화면 미리보기](#화면-미리보기) · [소스에서 빌드](#소스에서-빌드) · [업데이트 및 제거](#업데이트-및-제거)

![위젯 6개와 독이 보이는 바탕화면](docs/screenshots/desktop.png)

## 설치

**Linux · GNOME Shell 46–51** · 실행 패키지는 x86-64와 glibc 2.39 이상이 필요합니다. 아래 명령은 sudo 없이 일반 사용자로 실행하세요.

**간편 설치** · GNOME Shell과 시스템 Python 3.10 이상이 설치된 환경에서 Linux 실행 패키지를 사용하세요. GitHub의 소스 ZIP은 먼저 빌드해야 합니다. 설치기에 sudo를 붙이지 마세요.

### 1. 다운로드

[Releases](https://github.com/GYJeong-AI/Iseul/releases)에서 **iseul-1.0.0-linux-x86_64.tar.xz**와 **SHA256SUMS**를 같은 폴더에 내려받고, 해당 폴더에서 터미널을 여세요. 실행 패키지가 아직 없다면 [소스에서 빌드](#소스에서-빌드) 안내를 참고하세요.

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

파일 이름 옆에 **OK**가 표시되면 압축을 풀고 설치 환경을 확인하세요.

```sh
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
```

### 2. 설치하고 켜기

이슬 설정창과 전용 터미널을 닫고 압축을 푼 폴더에서 아래 명령을 실행하세요. 설치기가 신규 설치와 업데이트를 구분하고 필요한 패키지를 보여줍니다. **y**를 입력하면 진행하고 Enter만 누르면 취소합니다.

```sh
./install.py
```

Ubuntu·Debian·Fedora·Arch Linux에서는 누락된 패키지를 설치할 때만 sudo를 사용합니다. 패키지 관리자가 한 번 더 승인을 요청할 수 있습니다. 다른 배포판에서는 필요한 패키지를 직접 설치하세요. 점검만 하려면 `./install.py check`, 기본 동영상 플러그인까지 설치하려면 `./install.py --media`를 사용하세요.

확장 관리자에서 **Iseul**을 켜세요. 목록에 없으면 작업을 저장하고 다시 로그인하세요. 앱 목록에서 **Iseul**을 여세요. v41 사용자는 전환 전에 기존 확장을 꺼 주세요. 나중에 업데이트하거나 제거할 수 있도록 압축을 푼 폴더는 보관하세요.

## 화면 미리보기

이미지를 누르면 원본 크기로 볼 수 있습니다.

GNOME 50.1 격리 환경에서 예시 데이터로 촬영했습니다.

### 1. 클래식과 리퀴드 글래스

어느 테마에서든 라이트 모드와 다크 모드를 선택할 수 있습니다. 같은 배치에서 두 테마를 비교한 뒤 적용하세요.

| 클래식 | 리퀴드 글래스 |
|:---:|:---:|
| [![클래식](docs/screenshots/classic.png)](docs/screenshots/classic.png) | [![리퀴드 글래스](docs/screenshots/home.png)](docs/screenshots/home.png) |

### 2. 바탕화면 위젯 7종

달력, 할 일, 날씨, 저장공간, 즐겨찾기, 네트워크, 음악 중 필요한 위젯만 켜세요. 제목을 길게 눌러 옮기거나 배치 편집 화면에서 정리할 수 있습니다.

| 달력 설정 | 음악 재생 위젯 |
|:---:|:---:|
| [![달력 설정](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) | [![음악 재생 위젯](docs/screenshots/page-music.png)](docs/screenshots/page-music.png) |

### 3. 상단바 실시간 모니터링

상단바에 CPU·RAM·GPU·VRAM 사용률과 GPT 주간 잔여량을 표시할 수 있습니다. GPU 정보는 장치와 드라이버가 지원할 때 표시됩니다. GPT 잔여량은 기본적으로 꺼져 있으며, 첫 화면의 75%는 예시입니다. 네트워크 속도는 별도 위젯에서 확인하세요.

| 상단바 설정 | 네트워크 위젯 |
|:---:|:---:|
| [![상단바 설정](docs/screenshots/page-topbar.png)](docs/screenshots/page-topbar.png) | [![네트워크 위젯](docs/screenshots/page-network.png)](docs/screenshots/page-network.png) |

### 4. 독과 빠른 설정, 알림

Ubuntu Dock이나 Dash to Dock의 위치를 조정하세요. 빠른 설정과 달력, 알림 배너에도 같은 테마가 적용됩니다.

| 독 위치 설정 | 빠른 설정 |
|:---:|:---:|
| [![독 위치 설정](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![빠른 설정](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) |

[달력과 알림 패널 보기](docs/screenshots/glass-date.png)

### 5. Firefox 테마

프로필별로 불투명, 반투명, 유리 효과를 선택할 수 있습니다. Firefox를 먼저 닫고 테마를 적용하거나 복원한 다음 다시 실행하세요. 배경 흐림은 그래픽 환경에 따라 달라집니다.

| 유리 테마를 적용한 Firefox | 프로필별 테마 설정 |
|:---:|:---:|
| [![유리 테마를 적용한 Firefox](docs/screenshots/firefox-browser.png)](docs/screenshots/firefox-browser.png) | [![프로필별 테마 설정](docs/screenshots/firefox-glass.png)](docs/screenshots/firefox-glass.png) |

### 6. 터미널 테마

GNOME 터미널과 Ptyxis에서 창 배경과 상단바의 투명도를 따로 조절할 수 있습니다. 원하는 경우에만 터미널을 연동하세요.

| 리퀴드 글래스를 적용한 Ptyxis | 창과 상단바 설정 |
|:---:|:---:|
| [![리퀴드 글래스를 적용한 Ptyxis](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![창과 상단바 설정](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### 7. 사진·GIF·동영상 배경화면

사진이나 움직이는 배경을 선택하고 화면에 맞게 배치하세요. 동영상 재생에는 GStreamer와 파일 형식에 맞는 디코더가 필요합니다.

| 사진 위치 조절 | 동영상 재생 테스트 |
|:---:|:---:|
| [![사진 위치 조절](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) | [![동영상 재생 테스트](docs/screenshots/playing.png)](docs/screenshots/playing.png) |

### 8. 실시간 미리보기와 백업

공통 외관을 미리 보고 위젯별로 세부 설정을 조정하세요. Ctrl+F로 검색하고 Ctrl+S로 적용합니다. 설정을 크게 바꾸기 전에는 백업을 저장해 두세요.

| 공통 외관 | 데이터 관리 |
|:---:|:---:|
| [![공통 외관](docs/screenshots/shared.png)](docs/screenshots/shared.png) | [![데이터 관리](docs/screenshots/data-page.png)](docs/screenshots/data-page.png) |

## 업데이트 및 제거

설정창과 전용 터미널을 닫은 뒤 압축을 푼 폴더에서 필요한 명령 하나를 실행하세요. 업데이트할 때는 새 패키지를 사용하세요. 실행 중인 이슬 확장은 작업 중 잠시 꺼집니다. 이슬을 제거해도 설정과 데이터, 시스템 패키지는 남습니다.

- 업데이트 — `./install.py update`
- 이전 빌드로 복구 — `./install.py rollback`
- 제거 — `./install.py remove`
- 도중에 중단된 작업 복구 — `./install.py recover`

## 소스에서 빌드

아래 실행 및 빌드 도구를 준비하세요. 저장소 최상위 폴더에서 명령을 실행한 뒤 [2단계](#2-설치하고-켜기)로 이동하세요.

- Python 3.12, PyGObject, Pycairo, GObject Introspection, GTK 4.12+, Libadwaita 1.5+, GLib 2.76+, GdkPixbuf, PangoCairo, Soup 3
- Git, Rust, Cargo, Node.js, TypeScript (`tsc`), C, pkg-config, GLib/GIO & GStreamer 1.0 core/base headers, glib-compile-schemas, GTK 3, VTE 2.91

```sh
cargo fetch --locked --manifest-path planner/Cargo.toml
python3 -B tools/build.py
```

## 개인정보

날씨 위젯은 검색한 지역명과 예보에 필요한 좌표를 Open-Meteo에 보냅니다. GPT 잔여량 표시를 켜면 이 컴퓨터에 로그인된 Codex CLI 계정으로 남은 한도를 확인합니다. 백업은 암호화되지 않으며 할 일과 파일 경로가 포함될 수 있으니 공개하지 마세요. [Open-Meteo](https://open-meteo.com/en/terms)

---

한국어 상세 문서 · [사용법](docs/guide.ko.md) · [설치](docs/install.md) · [호환성](docs/compatibility.md) · [검증 결과](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [외부 구성 요소 안내](THIRD_PARTY_NOTICES.md)
