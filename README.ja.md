[![English](docs/images/language-en-idle.svg)](README.md) [![한국어](docs/images/language-ko-idle.svg)](README.ko.md) [![日本語](docs/images/language-ja-active.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-idle.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> Iseul — GNOME 用 macOS・iOS テーマ

Linux デスクトップで予定やタスク、天気をすぐに確認できます。7 種類のウィジェットを配置し、クラシックとリキッドグラスを適用前にプレビューできます。

[インストール](#インストール) · [スクリーンショット](#スクリーンショット) · [ソースからビルド](#ソースからビルド) · [更新と削除](#更新と削除)

![6 個のウィジェットとドックを配置したデスクトップ](docs/screenshots/desktop.png)

## インストール

**Linux · GNOME Shell 46–51** · ビルド済みパッケージには x86-64 と glibc 2.39 以上が必要です。sudo を使わずに実行してください。

**かんたんインストール** · GNOME Shell とシステムの Python 3.10 以降が必要です。Linux 用のビルド済みパッケージを使い、sudo を付けずに実行してください。GitHub のソース ZIP は先にビルドします。

### 1. ダウンロード

[Releases](https://github.com/GYJeong-AI/Iseul/releases) から **iseul-1.0.0-linux-x86_64.tar.xz** と **SHA256SUMS** を同じフォルダーに保存し、そこで端末を開きます。配布前の場合は[ソースからビルド](#ソースからビルド)してください。

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

**OK** と表示されたら、ファイルを展開して動作環境を確認します。

```sh
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
```

### 2. インストールと有効化

設定画面と専用端末を閉じ、展開先で以下を実行します。新規インストールか更新かを自動判定し、必要なパッケージを表示します。**y** で続行し、Enter だけで中止できます。

```sh
./install.py
```

Ubuntu、Debian、Fedora、Arch Linux では不足分の導入時のみ sudo を使います。パッケージマネージャーから再度確認を求められることがあります。ほかの環境では依存パッケージを手動で用意してください。確認のみなら `./install.py check`、動画用プラグインも含める場合は `./install.py --media` を使います。

**拡張機能 → Iseul** を有効にします。表示されない場合は作業を保存し、再ログインしてください。アプリ一覧から **Iseul** を開きます。v41 は切り替え前に無効にしてください。更新と削除のために展開したフォルダーを残してください。

## スクリーンショット

画像をクリックすると原寸で表示できます。

GNOME 50.1 の隔離環境でサンプルデータを使って撮影しました。

### 1. クラシックとリキッドグラス

テーマとライト・ダーク表示は別々に選べます。同じ配置で見比べてから適用できます。

| クラシック | リキッドグラス |
|:---:|:---:|
| [![クラシック](docs/screenshots/classic.png)](docs/screenshots/classic.png) | [![リキッドグラス](docs/screenshots/home.png)](docs/screenshots/home.png) |

### 2. 7 種類のウィジェット

カレンダー、タスク、天気、ストレージ、お気に入り、ネットワーク、音楽から選択できます。タイトルを長押ししてドラッグするか、配置エディターで移動します。

| カレンダー設定 | 音楽プレーヤー |
|:---:|:---:|
| [![カレンダー設定](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) | [![音楽プレーヤー](docs/screenshots/page-music.png)](docs/screenshots/page-music.png) |

### 3. リアルタイムのシステム情報

トップバーに CPU、RAM、GPU、VRAM の使用率を表示します。GPU 情報の表示には対応機器とドライバーが必要です。GPT の週間利用枠の残りも表示できます。初期設定ではオフで、冒頭の画像の 75% は表示例です。通信速度はネットワークウィジェットで確認できます。

| トップバー設定 | ネットワーク |
|:---:|:---:|
| [![トップバー設定](docs/screenshots/page-topbar.png)](docs/screenshots/page-topbar.png) | [![ネットワーク](docs/screenshots/page-network.png)](docs/screenshots/page-network.png) |

### 4. ドック、クイック設定、通知

Ubuntu Dock または Dash to Dock の位置を調整できます。クイック設定やカレンダー、通知バナーにも同じテーマが適用されます。

| ドックの位置 | クイック設定 |
|:---:|:---:|
| [![ドックの位置](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![クイック設定](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) |

[カレンダーと通知パネルを表示](docs/screenshots/glass-date.png)

### 5. Firefox テーマ

プロファイルごとに不透明・半透明・ガラスを選べます。適用や復元の前に Firefox を終了し、完了後に開き直してください。ぼかしは描画環境に依存します。

| ガラスを適用した Firefox | プロファイル設定 |
|:---:|:---:|
| [![ガラスを適用した Firefox](docs/screenshots/firefox-browser.png)](docs/screenshots/firefox-browser.png) | [![プロファイル設定](docs/screenshots/firefox-glass.png)](docs/screenshots/firefox-glass.png) |

### 6. 端末テーマ

GNOME 端末と Ptyxis で背景とタイトルバーの透明度を個別に調整できます。端末との連携は任意です。

| リキッドグラスの Ptyxis | ウィンドウとタイトルバー |
|:---:|:---:|
| [![リキッドグラスの Ptyxis](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![ウィンドウとタイトルバー](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### 7. 写真・GIF・動画の壁紙

静止画や動く壁紙の配置をプレビューできます。動画には GStreamer と形式に対応したデコーダーが必要です。

| 写真の位置 | 動画再生テスト |
|:---:|:---:|
| [![写真の位置](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) | [![動画再生テスト](docs/screenshots/playing.png)](docs/screenshots/playing.png) |

### 8. プレビューとバックアップ

共通設定を確認し、ウィジェットごとに調整できます。Ctrl+F で検索、Ctrl+S で適用します。大きな変更の前にバックアップを保存してください。

| 共通の外観 | データ管理 |
|:---:|:---:|
| [![共通の外観](docs/screenshots/shared.png)](docs/screenshots/shared.png) | [![データ管理](docs/screenshots/data-page.png)](docs/screenshots/data-page.png) |

## 更新と削除

設定画面と専用端末を閉じ、展開先で必要なコマンドを 1 つ実行します。更新には新しいパッケージを使います。操作中は拡張機能を一時停止します。削除後も設定、データ、システムパッケージは残ります。

- 更新 — `./install.py update`
- 前のビルドに戻す — `./install.py rollback`
- 削除 — `./install.py remove`
- 中断した処理を復旧 — `./install.py recover`

## ソースからビルド

以下の実行環境とビルドツールを用意し、リポジトリのルートで実行した後、[手順 2](#2-インストールと有効化) に進みます。

- Python 3.12, PyGObject, Pycairo, GObject Introspection, GTK 4.12+, Libadwaita 1.5+, GLib 2.76+, GdkPixbuf, PangoCairo, Soup 3
- Git, Rust, Cargo, Node.js, TypeScript (`tsc`), C, pkg-config, GLib/GIO & GStreamer 1.0 core/base headers, glib-compile-schemas, GTK 3, VTE 2.91

```sh
cargo fetch --locked --manifest-path planner/Cargo.toml
python3 -B tools/build.py
```

## プライバシー

天気機能は検索地名と座標を Open-Meteo に送信します。GPT の残り利用枠を表示する場合は、ログイン済みの Codex CLI を使って確認します。バックアップにはタスクやパスが含まれる場合があり、暗号化されないため公開しないでください。 [Open-Meteo](https://open-meteo.com/en/terms)

---

韓国語のガイド · [使い方](docs/guide.ko.md) · [インストール](docs/install.md) · [互換性](docs/compatibility.md) · [検証結果](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [サードパーティに関する表記](THIRD_PARTY_NOTICES.md)
