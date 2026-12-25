[![English](docs/images/language-en-idle.svg)](README.md) [![한국어](docs/images/language-ko-active.svg)](README.ko.md) [![日本語](docs/images/language-ja-idle.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-idle.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> 이슬(Iseul) — macOS·iOS GNOME 테마

리눅스 바탕화면에서 달력과 할 일, 날씨를 한눈에 확인하세요. 위젯 7개를 원하는 곳에 배치하고 클래식과 리퀴드 글래스 테마를 미리 볼 수 있습니다.

[설치](#설치) · [화면 미리보기](#화면-미리보기) · [소스에서 빌드](#소스에서-빌드) · [업데이트 및 제거](#업데이트-및-제거)

![위젯 6개와 독이 보이는 바탕화면](docs/screenshots/desktop.png)

## 설치

**Linux · GNOME Shell 46–51** · 실행 패키지는 x86-64와 glibc 2.39 이상이 필요합니다. 환경별 검증 범위가 다릅니다. 아래 명령은 sudo 없이 일반 사용자로 실행하세요.

### 1. 다운로드

[Releases](https://github.com/GYJeong-AI/Iseul/releases)에서 **iseul-1.0.0-linux-x86_64.tar.xz**와 **SHA256SUMS**를 같은 폴더에 받고 그곳에서 터미널을 여세요. 실행 파일이 아직 없다면 [소스에서 빌드](#소스에서-빌드)를 따라가세요.

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

체크섬이 **OK**일 때만 계속하세요. 진단 결과에서 누락된 구성 요소를 확인하세요.

```sh
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
./manage.py verify
./manage.py doctor
```

### 2. 설치하고 켜기

처음 설치할 때 아래 명령을 실행하세요. 먼저 둘러보려면 `./manage.py run`을 실행하고 설치 전에 창을 닫으세요. **적용**을 누르면 기존 Next 설정에 저장됩니다.

```sh
./manage.py install
./manage.py status
```

**확장 관리자 → Iseul**을 켜세요. 목록에 없으면 작업을 저장하고 다시 로그인하세요. 앱 목록에서 **Iseul**을 여세요. v41 사용자는 전환 전에 기존 확장을 꺼 주세요. 업데이트와 제거에 쓸 압축 해제 폴더는 보관하세요.

## 화면 미리보기

이미지를 누르면 원본 크기로 볼 수 있습니다.

### 리퀴드 글래스

| 다크 모드의 빠른 설정 | 라이트 모드의 달력과 알림 |
|:---:|:---:|
| [![다크 모드의 빠른 설정](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) | [![라이트 모드의 달력과 알림](docs/screenshots/glass-date.png)](docs/screenshots/glass-date.png) |

### 터미널

| 리퀴드 글래스를 적용한 Ptyxis | 창과 상단바 투명도 조절 |
|:---:|:---:|
| [![리퀴드 글래스를 적용한 Ptyxis](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![창과 상단바 투명도 조절](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### 위젯

| 위젯 배치 미리보기 | 달력 세부 설정 |
|:---:|:---:|
| [![위젯 배치 미리보기](docs/screenshots/home.png)](docs/screenshots/home.png) | [![달력 세부 설정](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) |

### 바탕화면

| 독 위치 설정 | 배경화면 선택 |
|:---:|:---:|
| [![독 위치 설정](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![배경화면 선택](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) |

GNOME 50.1 격리 환경에서 예시 데이터로 촬영했습니다.

사이드바에서 위젯을 켜고 바탕화면에서 제목을 길게 눌러 옮기세요. **Ctrl+F**로 설정을 찾고 **Ctrl+S**로 적용하세요. 독은 Ubuntu Dock이나 Dash to Dock을 사용합니다. Firefox와 터미널 테마는 선택 사항입니다.

## 업데이트 및 제거

설정창과 이슬 전용 터미널을 닫고 이슬 확장을 끄세요. 압축을 푼 폴더에서 원하는 명령 **하나만** 실행하세요. 업데이트는 새 패키지에서 실행합니다. 업데이트나 복구 후 확장을 다시 켜세요.

- 업데이트 — `./manage.py update`
- 이전 빌드로 복구 — `./manage.py rollback`
- 제거 — `./manage.py remove`

## 소스에서 빌드

아래 실행 및 빌드 도구를 준비하세요. 저장소 최상위 폴더에서 명령을 실행한 뒤 [2단계](#2-설치하고-켜기)로 이동하세요.

- Python 3.12, PyGObject, Pycairo, GObject Introspection, GTK 4.12+, Libadwaita 1.5+, GLib 2.76+, GdkPixbuf, PangoCairo, Soup 3
- Git, Rust, Cargo, Node.js, TypeScript (`tsc`), C, pkg-config, GLib/GIO & GStreamer 1.0 core/base headers, glib-compile-schemas, GTK 3, VTE 2.91

```sh
cargo fetch --locked --manifest-path planner/Cargo.toml
python3 -B tools/build.py
./manage.py verify
./manage.py doctor
```

## 개인정보

날씨는 지역 검색어와 좌표를 Open-Meteo에 전송합니다. 선택 기능인 주간 한도는 로컬 Codex 로그인을 사용합니다. 백업은 암호화되지 않으며 할 일과 파일 경로가 포함될 수 있으니 공개하지 마세요. [Open-Meteo](https://open-meteo.com/en/terms)

---

한국어 상세 문서 · [사용법](docs/guide.ko.md) · [설치](docs/install.md) · [호환성](docs/compatibility.md) · [검증 결과](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
