[![English](docs/images/language-en-idle.svg)](README.md) [![한국어](docs/images/language-ko-idle.svg)](README.ko.md) [![日本語](docs/images/language-ja-active.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-idle.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> Iseul — GNOME 用 macOS・iOS テーマ

Linux デスクトップで予定やタスク、天気をすぐに確認できます。7 種類のウィジェットを配置し、クラシックとリキッドグラスを適用前にプレビューできます。

[インストール](#インストール) · [スクリーンショット](#スクリーンショット) · [ソースからビルド](#ソースからビルド) · [更新と削除](#更新と削除)

![6 個のウィジェットとドックを配置したデスクトップ](docs/screenshots/desktop.png)

## インストール

**Linux · GNOME Shell 46–51** · 実行パッケージには x86-64 と glibc 2.39 以上が必要です。検証範囲は環境ごとに異なります。sudo を使わずに実行してください。

### 1. ダウンロード

[Releases](https://github.com/GYJeong-AI/Iseul/releases) から **iseul-1.0.0-linux-x86_64.tar.xz** と **SHA256SUMS** を同じフォルダーに保存し、そこで端末を開きます。配布前の場合は[ソースからビルド](#ソースからビルド)してください。

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

チェックサムが **OK** の場合のみ続行し、診断結果で不足している依存関係を確認します。

```sh
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
./manage.py verify
./manage.py doctor
```

### 2. インストールと有効化

初回は以下を実行します。先に設定を確認するには `./manage.py run` を実行し、インストール前に閉じます。**適用**すると既存の Next 設定に保存されます。

```sh
./manage.py install
./manage.py status
```

**拡張機能 → Iseul** を有効にします。表示されない場合は作業を保存し、再ログインしてください。アプリ一覧から **Iseul** を開きます。v41 は切り替え前に無効にしてください。更新と削除のために展開したフォルダーを残してください。

## スクリーンショット

画像をクリックすると原寸で表示できます。

### リキッドグラス

| ダークモードのクイック設定 | ライトモードのカレンダーと通知 |
|:---:|:---:|
| [![ダークモードのクイック設定](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) | [![ライトモードのカレンダーと通知](docs/screenshots/glass-date.png)](docs/screenshots/glass-date.png) |

### 端末

| リキッドグラスを適用した Ptyxis | ウィンドウとタイトルバーの透明度調整 |
|:---:|:---:|
| [![リキッドグラスを適用した Ptyxis](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![ウィンドウとタイトルバーの透明度調整](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### ウィジェット

| 配置のプレビュー | カレンダーの設定 |
|:---:|:---:|
| [![配置のプレビュー](docs/screenshots/home.png)](docs/screenshots/home.png) | [![カレンダーの設定](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) |

### デスクトップ

| ドックの位置 | 壁紙の選択 |
|:---:|:---:|
| [![ドックの位置](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![壁紙の選択](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) |

GNOME 50.1 の隔離環境でサンプルデータを使って撮影しました。

サイドバーでウィジェットを選び、タイトルを長押しして移動します。**Ctrl+F** で設定を検索し、**Ctrl+S** で適用します。ドックには Ubuntu Dock または Dash to Dock が必要です。Firefox と端末のテーマは任意です。

## 更新と削除

設定画面と専用端末を閉じ、Iseul を無効にします。展開先で必要なコマンドを **1 つだけ** 実行します。更新時は新パッケージを使用します。更新または復元後に再度有効にします。

- 更新 — `./manage.py update`
- 前のビルドに戻す — `./manage.py rollback`
- 削除 — `./manage.py remove`

## ソースからビルド

以下の実行環境とビルドツールを用意し、リポジトリのルートで実行した後、[手順 2](#2-インストールと有効化) に進みます。

- Python 3.12, PyGObject, Pycairo, GObject Introspection, GTK 4.12+, Libadwaita 1.5+, GLib 2.76+, GdkPixbuf, PangoCairo, Soup 3
- Git, Rust, Cargo, Node.js, TypeScript (`tsc`), C, pkg-config, GLib/GIO & GStreamer 1.0 core/base headers, glib-compile-schemas, GTK 3, VTE 2.91

```sh
cargo fetch --locked --manifest-path planner/Cargo.toml
python3 -B tools/build.py
./manage.py verify
./manage.py doctor
```

## プライバシー

天気機能は検索地名と座標を Open-Meteo に送信します。任意の週間上限表示はローカルの Codex ログインを使用します。バックアップにはタスクやパスが含まれる場合があり、暗号化されないため公開しないでください。 [Open-Meteo](https://open-meteo.com/en/terms)

---

韓国語のガイド · [使い方](docs/guide.ko.md) · [インストール](docs/install.md) · [互換性](docs/compatibility.md) · [検証結果](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
