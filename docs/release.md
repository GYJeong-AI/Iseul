# Iseul 1.0.0 공개 후보 점검표

GNOME 확장 번호는 1이다. 동일한 버전도 내용이 달라질 수 있으므로 `./manage.py verify`의 런타임 해시로 구분한다. 개발자 깃허브 바로 가기로 문구를 변경한 공개 후보는 `e458d68aa038f8cf93b18acaa0fa129c87519377ba3a3cf563b54620ccfdf098`이다. 이 값은 설치되는 확장 폴더를 식별한다. 설치기와 문서를 포함한 배포 파일 전체는 별도의 SHA256SUMS로 확인한다.

앱 설정 마지막 항목은 **개발자 깃허브 바로 가기**다. 이전 검색어인 ‘개발자 사이트’도 지원한다.

## 문구 변경 전 검증 기록 (빌드 `4ef40a32b3fb`)

직전 후보와 실행 파일 목록을 대조했다. 설정 화면과 검색을 담당하는 `studio/pages.py`, `studio/finder.py` 두 파일의 내용이 바뀌었다. 앱 설정 맨 아래에서 [개발자 GitHub 프로필](https://github.com/GYJeong-AI)을 기본 브라우저로 열 수 있다. 설정 검색에서 ‘깃허브’나 ‘GitHub’를 입력하면 해당 항목으로 이동한다.

| 검사 | 결과 | 범위 |
|---|---|---|
| 자동 회귀 | PASS | 이전 설치본을 포함해 183개 검사 프로세스 완료 |
| 앱 설정과 바로가기 | PASS | GNOME 46.0과 50.1 격리 세션에서 각각 15페이지, GTK 검사 272건. 검색 후 키보드 포커스와 마지막 행 위치, 임시 기본 브라우저의 정확한 HTTPS 주소 1회 수신, 뒤로 가기 확인 |
| 경고 검사 | PASS / FAIL | 두 환경 모두 앱 로그가 비었다. GNOME 50.1은 셸 검사도 통과했다. GNOME 46.0은 아래의 GIO 스트림 관련 GJS 경고 2건으로 셸 로그 검사 실패 |
| 개인 환경 | NOT_RUN | 개인 계정 업데이트, 실제 기본 브라우저의 외부 페이지 로딩, 실물 120Hz, 장시간 사용 및 원격 게시 |

## 직전 후보의 검증 기록

아래 호환성 및 성능 자료는 `62ab3ff0f1dd2ef22898c1782cd5a2bfa65fbe04a62da01a96f618ca06b3f195`에서 수집했다. 새 후보에서 전체 환경을 다시 시험하지 않았다.

| 검사 | 결과 | 조건 |
|---|---|---|
| 독립 빌드 | PASS | Linux x86-64, Rust 1.93.1, TypeScript 5.2.2. 분리한 소스에서 생성한 실행 파일과 자산 135개 일치 |
| 설치와 복구 | PASS | Ubuntu 24.04·24.10·25.10·26.04·26.10, Debian 13, Fedora 45, Arch 시험 이미지. 각 14단계. 이름 변경 전 Next 설치, 같은 버전 업데이트, 롤백, 제거 및 사용자 데이터 비교 포함 |
| GNOME 제어 | PASS | 위 8개 사용자 공간의 Shell 46.0·47.0·48.7·49.0·50.1·51.0·51.2. 가상 Wayland 출력, 빠른 설정과 달력 각 환경 28개 검사. 장치 제어는 시험용 값 사용 |
| 설정과 이전 | PASS | 별도 GNOME 50.1에서 GTK 15페이지, 153개 컨트롤, 조작 225건, 검사 266건. 빈 프로필, v41 이전, 백업 복원과 재활성화 |
| 위젯과 셸 | PASS | 입력, 할 일, 동영상, 전환, 터미널, 임시 프로필. 종료·재시작·로그아웃 등 16곳의 배경 픽셀 비교. 종료 동작은 모의 확인 창만 사용 |
| Firefox | PASS | 임시 프로필, Snap 제공 실행 파일 162.0.1과 Debian ESR 153.9.0. Blur my Shell의 고정·동적 배경과 원복. Snap 실행 파일의 정상 모드 우측 상단 1,484표본에서 변화 0건. 의도적으로 잘못된 합성 경로 198표본에서 30건 검출 |
| 화면과 접근성 | PASS | 2개 가상 출력에서 회전·분리·재연결·기본 화면 교체와 저장 위치 검증. 100·125·150% 전환, 별도 175% 가상 출력에서 1.4배 텍스트와 시계 정렬 검증. 가상 1440×900 화면에서 175·200% 전환은 지원 배율에 없어 NOT_RUN |
| 반복 시작과 종료 | PASS | GNOME 50.1 격리 세션 32회, 수명 관련 검사 128개. 중지 후 작업 프로세스와 Iseul 스타일 잔류 0. 장시간 상주와 구분 |
| X11 | PASS | Debian 13 Xvfb 입력 24개 검사로 한정 |
| 시스템 경고 | FAIL | GNOME 50.1의 숨은 기본 독이 첫 즐겨찾기를 갱신할 때 dash.js에서 firstIcon.icon이 null인 예외. 위젯 확장 둘과 Ubuntu Dock을 꺼도 기본 계산기로 재현 |
| 실사용 환경 | NOT_RUN | 실제 계정 설치·다음 로그인, 개인 Firefox 프로필, snapd 제한, 실물 120Hz, 실물 혼합 GPU·모니터 교체·절전 복귀, 배포판별 커널 부팅, 장시간 무누수 보증 |
| 원격 배포 | NOT_RUN | 서명·원격 저장소 검사·게시를 수행하지 않음 |

Ubuntu 24.04에서 본 GIO 스트림 이름 경고는 위젯을 시작하기 전 GNOME Shell 내부의 파이프 접근에서도 재현했다. GNOME 49의 DesktopAppInfo 경고는 Ubuntu Dock의 locations.js에서 발생했다. 기본 시스템이나 타 확장의 코드를 덮어쓰지 않는다. 이전 Firefox 시험에서는 탭 끌기 중 Mutter 경고, 긴 프레임과 장시간 메모리 변동이 있었다. 이번의 국소 화면 검사는 해당 문제의 해소를 입증하지 않는다.

화면 구성을 전환할 때의 Clutter 할당 경고도 남는다. 1440×900과 1024×768의 가상 모니터를 함께 쓴 별도 대조에서 기본 셸과 Iseul 각각 27건이었다. 두 조건 모두 기본 패널과 독의 아이콘에서 관측됐다. 경고를 필터로 숨기거나 시스템 셸을 패치하지 않았다.

이 표는 [이전 호환성 기록](compatibility.md) 및 [설정 목록](features.csv)과 구분한다. 표시된 PASS는 기재된 조건에 한정한다. 고유한 배포판 커널에서의 완전한 호환성이나 GNOME 확장 사이트의 승인을 의미하지 않는다. [GNOME 검토 지침](https://gjs.guide/extensions/review-guidelines/review-guidelines.html)은 해당 사이트의 별도 절차다.

## 성능을 비교한 방법

직전 작업 빌드 `c5c5f83e50e2`와 직전 공개 후보 `62ab3ff0f1dd`를 비교했다. 같은 GNOME 50.1 가상 Wayland 출력 1440×900, 120Hz, 1배, 같은 배경·창 이동과 입력으로 세 번씩 실행했다. CPU는 한 코어에 대한 셸과 자식 프로세스 합계다. 각 회차의 측정값 또는 백분위수를 구한 뒤 세 회차의 중앙값을 표시했다.

| 시나리오 | 직전 | 후보 |
|---|---:|---:|
| 창 이동 CPU | 15.38% | 15.38% |
| 창 이동 프레임 간격 중앙값 / p95 / p99 | 8.33 / 8.92 / 11.15 ms | 8.34 / 8.91 / 11.38 ms |
| 독 이동 CPU | 8.57% | 8.57% |
| 독 이동 프레임 간격 중앙값 / p95 / p99 | 8.33 / 9.07 / 10.02 ms | 8.34 / 9.17 / 9.98 ms |
| 설정 복원 중앙값 | 66.49 ms | 55.68 ms |
| 복원 중 파일 검증 프로세스 수 | 18 | 12 |

독은 직전 위치가 완전히 숨거나 열린 상태인 구간을 제외했다. CPU에는 정지 구간도 포함한다. 창 이동 중 후보의 가장 긴 간격은 3회 전체에서 28.26ms였다. 8.33ms 안에 모든 프레임이 표시된다는 보장은 없다. 렌더러와 자산은 이전 빌드와 동일하며 화면 성능 향상을 주장하지 않는다.

복원은 합성 할 일 500개와 목록을 담은 326,931바이트 보관본을 사용했다. GSettings 메모리 백엔드, 실제 파일 동기화, 프로세스별 첫 회 제외 후 각각 18회다. 복원 후 모든 값과 파일을 비교했다. 실제 dconf나 디스크 종류에 따라 달라질 수 있다.

6초 유휴 구간의 CPU 중앙값은 0.83%에서 1.65%로 높아졌다. 시작 직후의 편차를 확인하기 위해 같은 셸 조건에서 별도 세션을 직전 → 후보 → 후보 → 직전 순서로 실행했다. 각 세션은 준비 8.5초 이후 15초씩 3구간을 측정했다. 빌드별 6구간의 중앙값은 0.77% → 0.73%, 평균은 1.04% → 1.07%였다. 이 표본으로 지속적인 변화의 방향이나 원인을 단정하기 어렵다.

32회 종료 직후 측정한 GNOME Shell 전체 PSS의 첫 8회 평균은 269.95MiB, 마지막 8회는 273.49MiB였다. 측정용 강제 수집 후 이전 회차의 주요 객체는 표본에 남지 않았으며, 파일 디스크립터 개수는 증가하지 않았다. 셸 전체의 메모리 변화만으로 장기 누수 여부를 판정하지 않았다.

## 재현 순서

[설치 문서](install.md)의 도구와 의존성을 준비한다. 격리 시험에는 Linux의 임시 사용자 공간, GNOME Shell, PyGObject, Pillow와 관련 시험 프로그램이 필요하다. 일반 사용자는 설치를 위해 아래 개발자 검사를 실행할 필요가 없다.

```sh
python3 -B tools/build.py
./manage.py verify
./manage.py doctor
python3 -B tools/check.py
for crate in engine planner media
do
  cargo test --release --offline --locked --manifest-path "$crate/Cargo.toml"
done
```

`tools/session_audit.py`는 실행본 해시, 조작 성공 여부, 셸·설정창의 주요 로그를 별도 열로 판정한다. 경고나 예외가 있거나 근거가 빠지면 종료 코드 1을 반환한다. 결과를 검토할 때는 기본 GNOME 대조군과 함께 해석한다.

이름 변경 전 Next 빌드 폴더가 있으면 `tools/check.py --prior 경로`로 이전 설치 검사를 추가한다. GNOME을 실제 실행하는 검사는 일반 검사와 분리한다. 같은 이름의 결과가 이미 있으면 새 이름을 쓴다. 세션 도구가 v41, 배포판 루트나 테스트용 서비스를 요구하는 경우에는 해당 조건을 갖춘 별도 개발 환경에서 실행한다. 결과 JSON의 통과 여부와 shell.log의 경고·예외를 모두 확인한다.

```sh
python3 -B tests/guest_deploy.py --name clean-check
python3 -B tests/session.py --native-gl --case local_scene --name clean-scene --monitor 1440x900@120 --timeout 180
python3 -B tests/local_scene_pixels.py evidence/clean-scene
python3 -B tools/session_audit.py --manifest "$(python3 -B manage.py verify | python3 -c 'import json,sys; print(json.load(sys.stdin)["sha256"])')" evidence/clean-scene
```

## 공개용 파일 만들기

[GitHub 저장소 권장 사항](https://docs.github.com/en/repositories/creating-and-managing-repositories/best-practices-for-repositories)을 참고해 소스, 실행 패키지, 개인 시험 기록을 분리한다. 다음 명령은 로컬 폴더만 만든다. 기존 폴더는 덮어쓰지 않는다.

```sh
python3 -B tools/release.py --public-tree --name public
python3 -B tools/release.py --name candidate
python3 -B tests/prism_package.py --pair dist/candidate
(cd dist/candidate && sha256sum --check SHA256SUMS)
```

- `dist/public`이 저장소에 넣을 소스다. 빌드 결과, 의존성 사본, 화면 녹화, 로컬 작업 일지를 제외한다. 폴더 안의 파일 목록과 민감 정보 및 저작물의 배포 권한을 직접 검토한다. 자동 패턴 검사는 모든 개인 정보를 식별하지 못한다.
- `dist/candidate`에 실행 압축 파일과 오프라인 빌드용 소스 압축 파일을 둔다. 소스와 실행 파일을 연결하는 `build/release-inputs.json`이 없거나 일치하지 않으면 다시 빌드한다. 이 로컬 기록은 전자 서명이 아니다.
- `--reports`는 별도 시험실의 이력 전체를 묶는 개발 옵션이다. 공개용 출력에 사용하지 않는다. 문제를 재현할 때 개인 프로필 대신 합성 데이터를 사용한다.
