# Iseul 설치와 복구

## 간편 설치

Linux x86-64 실행 패키지를 풀고 일반 사용자로 `./install.py`를 실행한다. 시스템 Python 3.10 이상과 지원되는 GNOME Shell이 필요하다. GitHub의 소스 ZIP은 먼저 빌드해야 한다. 설치기는 앱을 처음 설치할지 업데이트할지 판단한다. 이슬 설정창과 전용 터미널을 먼저 닫는다.

- `./install.py check`는 시스템을 변경하지 않는다. 필요한 구성 요소가 갖춰지면 종료 코드 0, 설치할 항목이나 오류가 있으면 1을 반환한다.
- Ubuntu·Debian은 apt-get, Fedora는 dnf, Arch Linux는 pacman을 사용한다. 배포판을 인식하지 못하면 패키지 설치를 직접 처리해야 한다. GNOME 자체나 그래픽 드라이버는 자동으로 교체하지 않는다.
- 화면에서 명령과 대상을 확인한 뒤 y를 입력한다. 빈 입력이나 거절 시 중단한다. 누락된 패키지 설치에만 sudo를 사용한다. 저장소 연결, 관리자 인증과 추가 승인이 필요할 수 있다. 패키지 관리자에서 제시한 변경 내용을 확인한다.
- 동영상용 기본 플러그인까지 검사하려면 `./install.py --media`를 사용한다. 일부 형식은 추가 코덱이 필요하다. 독, 터미널, Firefox는 자동 설치하지 않는다.
- 첫 설치 후 확장 관리자에서 Iseul을 켠다. 변경된 코드를 읽지 못하면 다시 로그인한다. 업데이트는 새 패키지에서 `./install.py update`로 실행한다. 다른 빌드로 교체하기 직전에만 이슬을 일시 정지한다. 이전에 켜져 있었다면 원래 순서로 되돌린 뒤 셸에서 활성 상태를 확인한다. 같은 빌드를 다시 적용하거나 이미 꺼 둔 경우에는 확장을 전환하지 않는다.
- 셸이 응답하지 않거나 확장이 전환 중이면 잠시 후 다시 시도한다. 교체 후 활성 상태를 확인하지 못했을 때는 `./manage.py status`로 설치된 빌드를 확인하고, 확장 관리자에서 이슬을 다시 켜거나 재로그인한다. 강제 종료 후에는 `./install.py recover`를 실행하고 활성 상태도 확인한다.
- `./install.py recover`는 중단된 교체 기록을 정리하고 실행 아이콘을 복구한다. 이전 설치본으로 돌아가려면 `./install.py rollback`을 사용한다. `./install.py remove`는 설정, 사용자 데이터, 보관된 빌드와 시스템 패키지를 유지한다. 시스템 패키지 변경은 이슬의 롤백 범위에 포함되지 않는다.

## 기존 Desktop Widgets Next 사용자

Iseul은 이름과 아이콘이 바뀐 기존 Next의 업데이트다. 새 이름이 보이지 않으면 확장 ID `desktop-widgets-next@local`과 빌드 해시를 확인한다. v41과 Iseul은 별개의 설치본이다.

이 패키지는 앱 **1.0.0**, 확장 **1**을 유지한다. 파일 식별은 `build/desktop-widgets-next@local/checksums.json`의 SHA-256을 쓴다. 실행 패키지의 `BUILD.json`에 기록된 전체 해시를 `./manage.py verify`의 결과와 비교한다. 기존 앱과 확장 ID를 유지하므로 새 패키지를 다른 폴더에 풀어 두 빌드를 보관한다. v41의 설정과 데이터는 별도 경로에 남는다.

현재 실행 중인 설치본의 경우 `./manage.py status`와 `./manage.py verify`부터 실행한다. 전자는 계정에 설치된 빌드를, 후자는 풀어 둔 패키지를 확인한다. 미리보기 중 **적용**을 누르면 지금 쓰는 Next 설정도 바뀐다. 변경을 원하지 않으면 **취소**로 닫는다.

업데이트 시 작업을 저장하고 Next 전용 터미널과 설정창을 닫는다. 확장 관리자에서 설치된 Next 또는 Iseul만 끄고 아래 명령을 새 패키지 폴더에서 실행한다. 설치 도구가 확장의 활성 목록 및 앱과 전용 터미널의 세션 버스 소유자를 확인한다.

```sh
./manage.py update
./manage.py status
./manage.py history
```

교체 전 파일은 이력에 남는다. 확장 관리자에서 Iseul을 켜고 다음 정상 로그인 때 새 모듈을 확인한다. GNOME은 이미 불러온 코드를 로그인 세션 동안 저장할 수 있다. 기존 Next로 돌아갈 때도 작업을 저장하고 같은 조건에서 `./manage.py rollback`을 사용한다. 같은 버전이어도 파일 해시가 다른 가장 최근 빌드로 돌아간다. 설정과 할 일은 코드 교체와 별도로 보존한다. 특정 시점의 데이터를 복원하려면 아래 백업 절차도 진행해야 한다.

## 준비

일반 사용자 세션에서 작업한다. 실행 패키지는 Linux x86-64, glibc 2.39 이상을 대상으로 한다. GNOME 46~51 계열을 인식한다. 실제로 검사한 조합과 한계는 [호환성 표](compatibility.md)에 따로 정리했다. 관리자 계정으로 앱을 실행하지 않는다.

- 필수 런타임은 시스템 Python 3, PyGObject, Pycairo 및 GI용 Cairo 연결, GSettings, GNOME Shell, GTK 4.12 이상, Libadwaita 1.5 이상, GLib 2.76 이상, GdkPixbuf, PangoCairo, Soup 3이다. 빌드와 실행 모두 Python 3.12 이상에서 검사했다.
- 사진·GIF·동영상 지원에는 이미지 로더, GStreamer 1.0 런타임 및 소스 형식에 맞는 코덱이 필요하다. 하드웨어 디코더를 제공하는 배포판 플러그인이 있으면 GStreamer의 선택을 따른다. 파일의 코덱과 장치마다 다르다.
- CPU·RAM·저장공간·네트워크는 Linux에서 읽는다. GPU는 장치·드라이버가 제공하는 정보만 표시한다. 주간 잔여량은 기존 Codex CLI 로그인이 있고 사용자가 스위치를 켤 때 동작한다. 이 기능이 계정에 로그인하거나 키를 수집하지 않는다.
- 기존 시스템 독을 연동한다. 사용 중인 GNOME에 Ubuntu Dock 또는 호환 Dash to Dock이 없으면 화면에 겹치는 임시 독을 만들지 않는다. 터미널도 지원되는 기본 프로필이 있어야 한다. 설치기에서 확장이나 터미널을 대신 설치하지 않는다.

### 다운로드 검증

실행용과 오프라인 소스 압축 파일을 모두 받고 `SHA256SUMS`를 같은 폴더에 놓은 경우 아래처럼 검사한다. 필요한 패키지 하나만 내려받은 경우 그 파일의 `sha256sum` 출력을 제공된 목록과 대조한다. 해시는 파일의 일관성을 확인한다. 별도 서명이나 외부 패키지 저장소 배포는 **NOT_RUN**이다.

```sh
sha256sum --check SHA256SUMS
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
./manage.py verify
./manage.py doctor
```

`doctor`는 임시 홈과 메모리 설정 저장소에서 시스템 Python, GTK, 확장 대상, 아키텍처와 선택 구성 요소를 점검한다. `ready`가 거짓이면 누락된 런타임부터 확인한다. 시스템 패키지와 글꼴은 자동으로 변경하지 않는다. Ubuntu·Debian의 대표 패키지 이름은 `python3-gi`, `python3-gi-cairo`, `python3-cairo`, `gir1.2-adw-1`, `gir1.2-gtk-4.0`, `gir1.2-soup-3.0`, `gir1.2-gstreamer-1.0`, `gir1.2-gst-plugins-base-1.0`, `gstreamer1.0-plugins-base`, `gstreamer1.0-plugins-good`다. 다른 배포판은 해당 라이브러리의 패키지 이름을 확인한다. 이번 x86-64 빌드의 dw-engine은 GLIBC_2.39를 참조한다. 소스에서 다른 도구로 빌드했다면 doctor가 해당 실행 파일의 버전 문자열을 확인한다.

## 업데이트와 복원 중 충돌

업데이트가 중단되면 `./manage.py recover`로 상태를 확인한다. 이전 설치본의 무결성을 확인할 수 없으면 설치 기록을 삭제하지 않는다. 이때 이력 폴더나 복구 기록을 수동으로 지우지 말고 해당 빌드의 검증된 원본을 확보한다. 설정 백업을 복원할 때는 다른 창에서 같은 항목을 편집하지 않는다. 복원 대상 키가 처리 중 달라지면 해당 변경을 덮어쓰지 않고 중단하며 아래의 설정 복구 절차를 사용한다. 변경 대상이 아닌 설정은 그대로 유지한다.

## v41을 그대로 둔 채 검토

```sh
./manage.py status
./manage.py run --page home
```

설정창만 연다. 앱을 닫으면 창 크기와 마지막 페이지 등 Iseul 창 상태가 기록될 수 있다. **적용**과 **가져오기**는 실제 사용자 데이터에 쓰는 명령이다. 먼저 미리보려면 변경 후 취소한다. 실행 중인 인스턴스가 있다면 그 창으로 이동한다. 이미 설치된 다른 빌드가 실행 중인 경우 닫은 뒤 실행할 파일을 고른다.

## 이전과 전환

1. 변경이 잦은 작업을 저장한다. v41의 위치·할 일·배경화면이 바뀌는 도중에는 이전을 연기한다. Iseul에 새 값을 저장하기 전에 가져오는 것이 좋다.
2. 기존 환경을 유지하고 미리보기만 하려면 여기서 멈출 수 있다. 설치할 때는 `./manage.py install`을 실행한다. 앱 목록에 **Iseul**가 추가된다. 활성화는 사용자가 선택한다. 시스템 확장 목록이 아직 갱신되지 않았다면 다음 로그인 뒤 표시된다.
3. **가져오기 확인** 또는 **앱 설정 → Desktop Widgets v41에서 가져오기**를 누르고 키와 파일 개수를 확인한 다음 복사를 승인한다. GNOME이 v41을 설치된 확장으로 인식하면 꺼져 있거나 버전이 달라도 첫 화면에 가져오기가 표시된다. v41이 꺼져 있고 **가져오지 않고 시작**을 선택할 경우 별도 확인을 거쳐 Iseul을 켠다. 이전은 비어 있는 Iseul 대상만 사용한다. 같은 원본을 이미 가져왔으면 다시 복제하지 않는다. 내용이 변했다는 안내가 뜨면 다시 검사한다.
4. v41과 Iseul은 서로 다른 UUID와 저장 경로를 쓴다. 바탕화면을 Iseul로 전환하려면 기존 확장을 사용자가 끈 다음 앱의 **Iseul 켜기**를 누른다. 원래 확장을 지울 필요가 없다. 앱은 자동으로 로그아웃하거나 셸을 재시작하지 않는다.
5. 홈에서 장치별 미리보기를 확인한다. 개인 배경 파일은 URI로 연결되므로 원본 위치를 유지한다. 터미널은 미연동 상태로 복사한다. 기본 프로필 변경이 필요할 때만 **터미널 → 터미널 프로필 연동 → 적용** 뒤에 표시되는 안내를 확인한다.

명령줄로는 다음 순서로 확인한다. `NEXT`는 이 문서의 나머지 명령에서도 사용한다.

```sh
NEXT="$PWD/build/desktop-widgets-next@local"
/usr/bin/python3 -B "$NEXT/studio/migrate.py"
```

`available`, `destination`, `sha256`을 검토한다. 실제 복사를 승인하는 경우에만 직전 검사에서 출력한 값으로 `HASH`를 바꾸고 실행한다.

```sh
/usr/bin/python3 -B "$NEXT/studio/migrate.py" --apply --expected HASH
```

현재 사용 중인 Iseul 프로필로 강제 병합하지 않는다. 원본 파일, 제공된 해시, 새 프로필과 대기 표식을 검사한다. 대기 중인 복사는 원본과 대상이 이전 시점의 기록과 일치할 때에만 재개된다. 원본 변경, 다른 프로필, 링크와 손상된 입력을 발견하면 해당 내용을 보존하고 중단한다. Iseul에 이미 값을 저장한 경우에는 먼저 Iseul 백업을 만들고, 자동 병합 대신 두 환경에서 개별적으로 사용할 수 있다.

## 저장과 복원

- **앱 설정 → 파일로 백업**에서 새 `.dwn` 파일을 만든다. 백업에는 설정, 할 일, 즐겨찾기와 미디어 경로 등 개인 정보가 포함될 수 있다. 접근 권한은 소유자 전용이며 암호화하지 않는다. 원본 미디어 파일, 로그인 정보와 다른 프로그램의 프로필 복구 권한은 백업에 포함하지 않는다.
- **백업 복원**을 사용하기 전에 터미널 연동을 해제해 원래 값을 복원하고 Iseul 확장을 끈다. 복원 전 상태는 `$XDG_STATE_HOME/desktop-widgets-next/before-*.dwn`에 저장한다. 기본 상태 폴더는 `~/.local/state`다. 재시작 후 중단된 기록이 있으면 **중단된 복원 되돌리기**를 선택한다.
- 할 일과 배경화면 최근 목록은 저장하기 직전 한 세대를 같은 데이터 폴더의 `.dwn-tasks.previous`와 `.dwn-library.previous`에 비공개로 보관한다. 이 파일들은 전체 백업과 별개다. 자동 저장이 반복되면 교체된다. 이전과 복원은 현재 엔진으로 원본 JSON을 읽어 본 뒤 계속한다. 모르는 버전이나 손상된 파일 때문에 중단되면 원본을 보존하고 별도 사본에서 복구한다. 앱 설정 초기화와 앱 제거는 전체 사용자 데이터 삭제 명령이 아니다. 중요한 일정과 미디어는 별도로 백업한다.

```sh
/usr/bin/python3 -B "$NEXT/studio/archive.py" backup "$HOME/Next-private.dwn"
/usr/bin/python3 -B "$NEXT/studio/archive.py" restore "$HOME/Next-private.dwn"
```

두 번째 명령은 검사다. 적용하거나 중단된 복원을 되돌릴 때에만 각각 다음 중 해당하는 명령을 실행한다. `HASH`는 복원 검사에서 출력한 해시다.

```sh
/usr/bin/python3 -B "$NEXT/studio/archive.py" restore "$HOME/Next-private.dwn" --apply --expected HASH
/usr/bin/python3 -B "$NEXT/studio/archive.py" recover --apply
```

## 업데이트·제거·되돌리기

[Firefox 테마](firefox-theme.md)는 브라우저 프로필에 별도로 저장된다. 이전 테마로 돌아가려면 앱을 제거하거나 이전 빌드로 전환하기 전에 해당 프로필의 **기존 테마 복원**을 사용한다.

앱 업데이트나 롤백은 Firefox 프로필의 CSS를 자동으로 바꾸지 않는다. 새 버전으로 전환한 뒤 **Firefox → 새로고침**에서 사용 중이 아닌 프로필을 선택하고 **업데이트 검토…**를 누른다. 예전 Aurora의 특정 외관으로 되돌리려면 새 앱에서 먼저 **기존 테마 복원**을 마치고, 원하는 기존 빌드로 돌아간 뒤 그 빌드에서 해당 프로필에 다시 적용한다. 구형 도구는 버전과 모드가 같으면 내용 차이를 놓칠 수 있다. 작업 도중 중단 표시가 있으면 [프로필 복구 절차](firefox-theme.md)를 먼저 따른다.

다음은 각각 독립적인 작업이다. 모든 명령을 차례로 실행하지 않는다. 터미널 연동 자체를 제거할 때에는 Iseul에서 터미널 연동을 끄고 적용한다. 코드 교체 전에는 열어 둔 작업을 저장하고 전용 터미널과 설정창을 닫은 뒤 Iseul 확장을 끈다.

| 목적 | 명령 | 결과 |
|---|---|---|
| 설치 상태 확인 | `./manage.py status` | 해시, 설치 경로, 저널 여부 |
| 새 버전 설치 | 새 패키지 폴더에서 `./manage.py update` | 현재 설치본을 보관한 뒤 검증된 파일로 교체 |
| 보관 목록 | `./manage.py history` | 보관된 앱 버전 식별자 확인 |
| 직전의 다른 빌드 복원 | `./manage.py rollback` | 설정 파일은 유지 |
| 선택한 빌드 복원 | `./manage.py rollback --release ID` | ID는 history의 목록에서 선택 |
| 중단된 파일 교체 정리 | `./manage.py recover` | 트랜잭션 상태를 대조해 설치 경로와 실행 항목을 복구 |
| 앱 제거 | `./manage.py remove` | 기존 설치본은 보관함에 이동. 사용자 설정과 데이터는 유지 |

예상하지 못한 파일·링크·사용자 편집이 있으면 자동 덮어쓰기를 중지한다. 이전 상태를 보존하지 않은 채 설치 디렉터리를 강제로 삭제하지 않는다. 비정상 종료 후 터미널 복구 기록이 남았다면 Iseul을 끈 상태에서 `/usr/bin/python3 -B "$NEXT/platform/terminal/profiles.py" restore`를 실행한다. 관리한 값만 복원하며 이후 사용자가 따로 편집한 값과 충돌하면 보존한다. Ptyxis의 기존 프로세스는 이전 상단바를 유지할 수 있다. Iseul의 열기 기능은 별도 프로세스로 새 창을 연다. GNOME Terminal의 전용 상단바는 Iseul의 열기 기능에서 시작한 서버 범위에서만 적용한다.

GNOME은 이미 불러온 JS 모듈을 세션 동안 유지할 수 있다. 교체한 새 구현이 필요한 경우 다음 로그인에서 활성화한다. 기존 데스크톱으로 돌아가려면 Iseul을 끄고 v41을 켠다. 이전 뒤 새로 입력한 데이터가 v41로 역동기화되지는 않는다.

### 경로

기본 `XDG_DATA_HOME`은 `~/.local/share`다.

| 구분 | 상대 경로 또는 식별자 |
|---|---|
| Iseul 실행 파일과 셸 모듈 | `gnome-shell/extensions/desktop-widgets-next@local` |
| 앱 목록 항목 | `applications/io.github.desktopwidgets.Next.desktop` |
| 사진 목록·할 일·과거 링크 보존 | `desktop-widgets-next/` |
| 파일 교체 저널·보관 버전 | `desktop-widgets-next-deploy/` |
| 설정 | `org.gnome.shell.extensions.desktop-widgets-next`, `io.github.desktopwidgets.Next` |
| v41 원본 | `desktop-widgets/`, `gnome-shell/extensions/desktop-widgets@local` |

## 다른 데스크톱과 소스 빌드

Plasma·Cinnamon·Xfce용 상태 표시는 GNOME 전체 설치와 독립적이다. `python3 -B portable.py plasma install`, `python3 -B portable.py cinnamon install`, `python3 -B portable.py xfce install` 중 사용하는 데스크톱만 선택한다. 추가한 구성 요소를 해당 데스크톱의 위젯 목록에서 배치한다. Xfce는 Genmon 플러그인의 명령 입력에 `status`가 반환하는 명령을 사용한다. 패널 구성은 자동 변경하지 않는다. 해당 명령의 마지막 인수를 `status`, `update`, `remove`로 바꿔 각각 실행한다. `rollback --release ID`로 돌아갈 때는 해당 모듈의 보관 식별자를 쓴다.

소스 패키지는 Cargo 의존성 15개를 별도 `vendor`에 포함하고 네트워크를 끈다. Python, Rust·Cargo, Node.js, TypeScript, C 컴파일러, pkg-config, GLib/GIO 및 GStreamer core와 base 개발 헤더, `glib-compile-schemas`를 준비한다. GNOME Terminal 전용 모듈을 빌드할 때는 GTK 3 및 VTE 2.91 공유 라이브러리도 필요하다. 테스트용 스크립트에는 Pillow·FFmpeg·D-Bus·PipeWire·GJS·bubblewrap 등 추가 도구가 필요하다.

```sh
python3 -B tools/build.py
./manage.py verify
./manage.py doctor
```

`--no-terminal-module`은 GTK 3 전용 상단바 모듈을, `--without-native-media`는 Rust 동영상 엔진을 제외하고 빌드한다. 후자는 GI 기반 GStreamer 경로를 사용한다. 제공된 실행 패키지는 두 구성 요소를 모두 포함한다. 빌드 결과가 이전 빌드와 동일하다는 검증은 동일한 컴파일러·도구와 고정된 의존성에서 수행했다.
