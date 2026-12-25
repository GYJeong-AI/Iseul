[![English](docs/images/language-en-idle.svg)](README.md) [![한국어](docs/images/language-ko-idle.svg)](README.ko.md) [![日本語](docs/images/language-ja-idle.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-active.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> Iseul — GNOME 的 macOS 与 iOS 主题

在 Linux 桌面上查看日历、待办事项和天气。自由摆放 7 种小组件，在应用前预览经典或液态玻璃主题。

[安装](#安装) · [界面预览](#界面预览) · [从源码构建](#从源码构建) · [更新与卸载](#更新与卸载)

![带有 6 个小组件和程序坞的桌面](docs/screenshots/desktop.png)

## 安装

**Linux · GNOME Shell 46–51** · 预编译包需要 x86-64 和 glibc 2.39 或更高版本。各环境的测试范围不同。请使用普通用户运行以下命令，无需 sudo。

### 1. 下载

从 [Releases](https://github.com/GYJeong-AI/Iseul/releases) 下载 **iseul-1.0.0-linux-x86_64.tar.xz** 和 **SHA256SUMS** 到同一文件夹，在该目录打开终端。如果尚未发布安装包，请[从源码构建](#从源码构建)。

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

仅在校验结果为 **OK** 时继续。请检查诊断结果中是否有缺失的依赖项。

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

### 液态玻璃

| 深色模式下的快捷设置 | 浅色模式下的日历与通知 |
|:---:|:---:|
| [![深色模式下的快捷设置](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) | [![浅色模式下的日历与通知](docs/screenshots/glass-date.png)](docs/screenshots/glass-date.png) |

### 终端

| 应用液态玻璃的 Ptyxis | 调整窗口与标题栏的透明度 |
|:---:|:---:|
| [![应用液态玻璃的 Ptyxis](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![调整窗口与标题栏的透明度](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### 小组件

| 预览布局 | 自定义日历 |
|:---:|:---:|
| [![预览布局](docs/screenshots/home.png)](docs/screenshots/home.png) | [![自定义日历](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) |

### 桌面

| 设置程序坞位置 | 选择壁纸 |
|:---:|:---:|
| [![设置程序坞位置](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![选择壁纸](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) |

在隔离的 GNOME 50.1 环境中使用示例数据截取。

在侧栏选择小组件，长按并拖动标题来移动。用 **Ctrl+F** 搜索设置，按 **Ctrl+S** 应用。程序坞依赖 Ubuntu Dock 或 Dash to Dock。Firefox 和终端主题可选。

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

天气功能会将地点搜索词和坐标发送给 Open-Meteo。可选的每周额度功能使用本地 Codex 登录。备份未经加密，可能包含任务和文件路径，请勿公开。 [Open-Meteo](https://open-meteo.com/en/terms)

---

韩文详细文档 · [使用指南](docs/guide.ko.md) · [安装](docs/install.md) · [兼容性](docs/compatibility.md) · [验证结果](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
