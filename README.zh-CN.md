[![English](docs/images/language-en-idle.svg)](README.md) [![한국어](docs/images/language-ko-idle.svg)](README.ko.md) [![日本語](docs/images/language-ja-idle.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-active.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> Iseul — GNOME 的 macOS 与 iOS 主题

在 Linux 桌面上查看日历、待办事项和天气。自由摆放 7 种小组件，在应用前预览经典或液态玻璃主题。

[安装](#安装) · [界面预览](#界面预览) · [从源码构建](#从源码构建) · [更新与卸载](#更新与卸载)

![带有 6 个小组件和程序坞的桌面](docs/screenshots/desktop.png)

## 安装

**Linux · GNOME Shell 46–51** · 预编译包需要 x86-64 和 glibc 2.39 或更高版本。请使用普通用户运行以下命令，无需 sudo。

**安装前请确认** · 系统依赖齐全时，只需一条命令即可安装。`./manage.py doctor` 只检查依赖，缺少的包需要另行安装。安装后请手动启用 GNOME 扩展。GitHub 源码 ZIP 需要先构建。

### 1. 下载

从 [Releases](https://github.com/GYJeong-AI/Iseul/releases) 下载 **iseul-1.0.0-linux-x86_64.tar.xz** 和 **SHA256SUMS** 到同一文件夹，在该目录打开终端。如果尚未发布安装包，请[从源码构建](#从源码构建)。

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

看到 **OK** 后，解压安装包并检查系统依赖。

```sh
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
./manage.py verify
./manage.py doctor
```

### 2. 安装并启用

首次安装请执行以下命令。如需预览，先运行 `./manage.py run`，安装前关闭窗口。点击“应用”会写入现有 Next 配置。

```sh
./manage.py install
./manage.py status
```

在“扩展”中启用 **Iseul**。若未显示，请保存工作并重新登录。然后从应用列表打开 **Iseul**。切换前请停用旧版 v41 扩展。保留解压目录以便更新或卸载。

## 界面预览

点击图片可查看原图。

以下截图来自独立的 GNOME 50.1 测试环境，使用的是示例数据。

### 1. 经典与液态玻璃

主题和浅色、深色模式可以单独设置。在同一布局中对比效果后再应用。

| 经典 | 液态玻璃 |
|:---:|:---:|
| [![经典](docs/screenshots/classic.png)](docs/screenshots/classic.png) | [![液态玻璃](docs/screenshots/home.png)](docs/screenshots/home.png) |

### 2. 7 种桌面小组件

按需启用日历、待办事项、天气、存储、收藏夹、网络和音乐。长按并拖动标题，或使用布局编辑器调整位置。

| 日历设置 | 音乐播放器 |
|:---:|:---:|
| [![日历设置](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) | [![音乐播放器](docs/screenshots/page-music.png)](docs/screenshots/page-music.png) |

### 3. 实时系统监控

顶栏可显示 CPU、内存、GPU 和显存使用率。GPU 数据取决于硬件和驱动支持。你还可以开启 GPT 每周剩余额度显示。此功能默认关闭，首图中的 75% 为示例值。网络传输速度可在网络小组件中查看。

| 顶栏设置 | 网络小组件 |
|:---:|:---:|
| [![顶栏设置](docs/screenshots/page-topbar.png)](docs/screenshots/page-topbar.png) | [![网络小组件](docs/screenshots/page-network.png)](docs/screenshots/page-network.png) |

### 4. 程序坞、快捷设置与通知

调整 Ubuntu Dock 或 Dash to Dock 的位置。快捷设置、日历和通知横幅也会采用相同主题。

| 程序坞位置 | 快捷设置 |
|:---:|:---:|
| [![程序坞位置](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![快捷设置](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) |

[查看日历和通知面板](docs/screenshots/glass-date.png)

### 5. Firefox 主题

为不同配置文件选择不透明、半透明或玻璃效果。应用或还原主题前请关闭 Firefox，完成后重新打开。背景模糊效果取决于图形环境。

| 玻璃主题下的 Firefox | 配置文件设置 |
|:---:|:---:|
| [![玻璃主题下的 Firefox](docs/screenshots/firefox-browser.png)](docs/screenshots/firefox-browser.png) | [![配置文件设置](docs/screenshots/firefox-glass.png)](docs/screenshots/firefox-glass.png) |

### 6. 终端主题

可分别调整 GNOME 终端和 Ptyxis 的窗口背景及标题栏透明度。终端集成可按需启用。

| 液态玻璃下的 Ptyxis | 窗口与标题栏 |
|:---:|:---:|
| [![液态玻璃下的 Ptyxis](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![窗口与标题栏](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### 7. 照片、GIF 与视频壁纸

选择静态或动态壁纸，预览画面位置。视频播放需要 GStreamer 和对应格式的解码器。

| 照片位置 | 视频播放测试 |
|:---:|:---:|
| [![照片位置](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) | [![视频播放测试](docs/screenshots/playing.png)](docs/screenshots/playing.png) |

### 8. 实时预览与备份

先预览通用外观，再单独调整每个小组件。按 Ctrl+F 搜索，按 Ctrl+S 应用。进行较大更改前请备份设置。

| 通用外观 | 数据管理 |
|:---:|:---:|
| [![通用外观](docs/screenshots/shared.png)](docs/screenshots/shared.png) | [![数据管理](docs/screenshots/data-page.png)](docs/screenshots/data-page.png) |

## 更新与卸载

关闭设置和专用终端，停用 Iseul。在解压目录中只执行所需的**一条**命令。更新时使用新包。更新或回退后重新启用扩展。

- 更新 — `./manage.py update`
- 恢复上一版本 — `./manage.py rollback`
- 卸载 — `./manage.py remove`

## 从源码构建

准备以下运行及构建依赖，在仓库根目录执行命令，然后继续[第 2 步](#2-安装并启用)。

- Python 3.12, PyGObject, Pycairo, GObject Introspection, GTK 4.12+, Libadwaita 1.5+, GLib 2.76+, GdkPixbuf, PangoCairo, Soup 3
- Git, Rust, Cargo, Node.js, TypeScript (`tsc`), C, pkg-config, GLib/GIO & GStreamer 1.0 core/base headers, glib-compile-schemas, GTK 3, VTE 2.91

```sh
cargo fetch --locked --manifest-path planner/Cargo.toml
python3 -B tools/build.py
./manage.py verify
./manage.py doctor
```

## 隐私

天气功能会将地点搜索词和坐标发送给 Open-Meteo。开启 GPT 额度显示后，应用会通过已登录的 Codex CLI 查询剩余额度。备份未经加密，可能包含任务和文件路径，请勿公开。 [Open-Meteo](https://open-meteo.com/en/terms)

---

韩文详细文档 · [使用指南](docs/guide.ko.md) · [安装](docs/install.md) · [兼容性](docs/compatibility.md) · [验证结果](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)
