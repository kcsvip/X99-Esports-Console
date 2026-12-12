# X99电竞控制台

> 纯 PySide6 Qt Widgets 桌面客户端 · 零 Web / 零 Node / 零浏览器 / 零 HTTP 服务
> 作者 **Kcs** · GPL-3.0 · <https://github.com/kcsvip/X99-Esports-Console>

为 X99 平台（精粤 X99M GAMING D3/ARGB 等）本机硬件写的控制台：温度、风扇、ARGB 灯效、外设、电源、场景与状态栏托盘，全部在本地读写，**不是模拟数据**。

## 界面预览

下图是真机界面（已脱敏：主机名、用户名、本机路径均已替换）：

![X99电竞控制台 · 界面总览](docs/screenshots/00-all-pages.png)

| 总览 · 实时监控 | ARGB 灯效 · 33 组预设 |
| --- | --- |
| ![总览](docs/screenshots/01-overview.png) | ![ARGB 灯效](docs/screenshots/03-argb.png) |

| 动态特效 · 逐帧灯珠预览 | 设置关于 · 作者 / 捐赠 / 自动更新 |
| --- | --- |
| ![动态特效](docs/screenshots/04-effects.png) | ![设置关于](docs/screenshots/06-about.png) |

| 硬件档案 · 型号完整显示 | 散热控制 · 智能调速 |
| --- | --- |
| ![硬件档案](docs/screenshots/01b-hardware.png) | ![散热控制](docs/screenshots/02-cooling.png) |

首次启动还会看到一次性的[作者与捐赠提示](docs/screenshots/07-welcome.png)。更多页面（外设中心等）见 [`docs/screenshots/`](docs/screenshots/)。

## 功能

| 页面 | 内容 |
| --- | --- |
| 总览 | CPU / GPU / 内存 / 磁盘 / 温度 / 转速实时卡片、电源计划快捷切换 |
| 硬件档案 | 主板、CPU、GPU、内存、磁盘、传感器、可用电源计划（点击即切换）；**换件自动识别并更新** |
| 散热控制 | 风扇占空比、手动 / 智能 / 主板默认三种模式、自定义温度曲线 |
| ARGB 灯效 | 固件真实灯效编号 + 33 组预设（经典 / 动感 / 氛围 / 节日），颜色、速度、亮度、灯珠数、区域 |
| 动态特效 | 8 种逐帧软件灯效（彗星 / 火焰 / 闪烁 / 追逐 / 彩虹 / 呼吸 / 星点 / 波浪）+ 实时预览 |
| 场景联动 | 按温度、负载、时间自动切换灯效与风扇 |
| 外设中心 | Raw Input 键鼠统计、无线设备电量（只读） |
| 历史曲线 | 温度 / 转速 / 负载趋势与警报 |
| 系统监控 | 托盘实时图标、悬停明细、集成菜单、开机自启、悬浮窗 |
| 设置关于 | 刷新频率、运行日志、数据源说明、**作者 / 捐赠收款码 / GitHub 自动更新** |

其它特性：

- **换件自动更新**：启动后及每 5 分钟用 WMI 重新读取 CPU / 主板 / 内存 / 显卡 / 存储 / 网卡 / 声卡，与档案指纹比对；真正换件时自动写回并刷新界面（也可在硬件档案页点「重新检测硬件」）。传感器说明、电源计划、自定义名称等不会被覆盖。
- **首次启动提示**：弹出一次作者与捐赠说明（可点收款码大图 / 打开项目主页），确认后不再打扰。
- **单实例**：Windows 命名互斥体 + `QLocalServer`，重复启动只唤起已有窗口。
- **状态栏常驻**：托盘双击 / 单击唤起主窗口，菜单可直接切灯效、风扇、电源。
- **退出记住设置**：`runtime_state.json` 保存灯效、风扇模式、动态特效、页面、分类等，重启后写回硬件。
- **纯客户端**：不含 `QWebEngineView`，不监听端口，不依赖 Node.js 或浏览器。
- **自动更新**：读取本仓库的 GitHub Release，详见下文。

## 直接使用（无需 Python）

到 [Releases](https://github.com/kcsvip/X99-Esports-Console/releases) 下载其一：

- `SYSTEM_CONTROL_Setup_<版本>.exe` —— 中文安装向导，创建桌面 / 开始菜单 / 开机自启快捷方式。
- `SYSTEM_CONTROL.exe` —— 单文件绿色版，双击即用，无需管理员权限。

配置、历史、日志统一写在 `%LOCALAPPDATA%\SYSTEM CONTROL\`，程序目录保持只读；卸载不会删除个人配置。

> **温度/风扇已开箱可用**：安装包与单文件版都内嵌 `X99硬件监控.exe`、LibreHardwareMonitor
> 及其依赖，首次启动时自动部署到 `%LOCALAPPDATA%\SYSTEM CONTROL\hwmon\`，数据写在同目录的
> `data\`，配置与数据源全部集中，无需再单独安装「X99控制台」。若检测到旧版遗留目录，
> 会自动备份配置、把它移入回收站（可恢复），并把开机监控任务改名。
> 新版 LHM 仍需 [PawnIO 内核驱动](https://github.com/namazso/PawnIO.Setup/releases)，
> 官方签名安装包已随包，安装向导会在缺少驱动时静默安装。若快照在刷新、GPU 温度正常，
> 但 CPU/风扇是 `--`，就是典型的驱动缺失「假成功」，可在「设置关于 → 数据源与兼容性」
> 一键检测安装（退出码 3010 按成功处理）。详见 [硬件接入说明](docs/HARDWARE.md)。

## 从源码运行

```bash
pip install -r requirements.txt
python native_client.py
```

Python 3.13（与随包 `hid.cp313-win_amd64.pyd` 对应）。源码版直接读写本机数据目录下的 JSON；没有对应硬件时界面显示 `--`，不会崩溃。把 `examples/` 里的样例复制到项目根目录可作为初始配置。

## 构建发行包

```bash
python build_installer.py    # -> SYSTEM_CONTROL_Setup_<版本>.exe（Inno Setup 6）
python build_onefile.py      # -> SYSTEM_CONTROL.exe（PyInstaller onefile）
python verify_setup.py       # 安装包内容验收
python verify_onefile.py     # 单文件版验收
```

需要本机安装 [Inno Setup 6](https://jrsoftware.org/isdl.php)（`ISCC.exe`），以及 `_vendor/hid.cp313-win_amd64.pyd`、`_battery/` 里的第三方便携组件。若 `_vendor/` 里放有官方签名的 `PawnIO_setup.exe`（配套 `PAWNIO_COPYING.txt`），安装包与单文件版会自动随附，用于缺少 LHM 内核驱动时静默安装。版本号唯一来源是 `native_update.py` 的 `APP_VERSION`，构建脚本与界面都从它读取。

## 硬件数据源

| 数据源 | 接口 / 位置 | 用途 |
| --- | --- | --- |
| `hwmon.json` / `hwmon_cmd.json` | `%LOCALAPPDATA%\SYSTEM CONTROL\data\` | 温度、转速、风扇占空比（由随包的 X99 硬件监控程序写入；LHM 0.9.5+ 需 PawnIO 驱动） |
| JIGUANG ARGB V2 | USB HID `1A86:E30B` | 固件灯效模式、颜色、速度、亮度 |
| Direct Mode | CDC 串口（默认 COM5） | 逐灯珠逐帧软件灯效 |
| 键鼠 | Windows Raw Input | 按键 / 移动距离统计 |
| 无线设备电量 | `WirelessBattery.exe --list/--dump` | 只读电量，不修改设备 |
| 系统指标 | PowerShell 性能计数器 | CPU / GPU / 内存 / 磁盘 / 网络 |

更多接入细节见 [docs/HARDWARE.md](docs/HARDWARE.md)。

## GitHub 自动检测更新

- 接口：`https://api.github.com/repos/kcsvip/X99-Esports-Console/releases/latest`
- 启动约 6 秒后静默检查一次（设置页可关闭「启动时自动检查 GitHub 新版本」）；也可在「设置关于」点 **检查更新** 手动查询。
- 发现新版本后显示版本号、发布时间、更新说明与安装包大小，可 **打开发布页** 或 **下载新版本**（保存到 `Downloads`，完成后询问是否打开）。
- 网络请求在后台线程执行，**只读取公开的 Release 元数据，不上传任何本机硬件 / 配置 / 按键数据**；离线时优雅降级为「无法连接 GitHub」。
- 发版约定：tag 用 `vX.Y.Z`，Release 资产包含 `SYSTEM_CONTROL_Setup_X.Y.Z.exe` 与 `SYSTEM_CONTROL.exe`，客户端会自动优先挑选安装包。修改仓库地址只需改 `native_update.py` 顶部的 `REPO_OWNER` / `REPO_NAME`。

## 反馈问题与捐赠名单

两项都通过开源社区实现，入口在「设置关于」页：

- **一键反馈问题**：打开仓库的新建 Issue 页，并按 [问题反馈模板](.github/ISSUE_TEMPLATE/bug_report.md) 预填标题与环境摘要；「复制诊断信息」可把版本、系统、数据源状态与最近日志摘要放进剪贴板，方便粘贴。客户端**只构造链接与本地文本，不自动上传任何内容**，是否提交由你在浏览器里决定。
- **捐赠名单**：名单维护在 [`docs/DONORS.md`](docs/DONORS.md)，捐赠后可通过 [上榜表单](.github/ISSUE_TEMPLATE/donation.md) 提 Issue 或直接提 PR，作者核对后合并。客户端从 GitHub 拉取该文件并在弹窗里展示，后台线程执行、离线时降级为提示，名单更新不需要升级软件。
- 也可在「设置关于」直接打开 [Issues 列表](https://github.com/kcsvip/X99-Esports-Console/issues) 查看已有问题，避免重复反馈。

## 目录结构

```
native_client.py     主窗口、十页 UI、交互、持久化、托盘
native_core.py       硬件 / 配置数据层（hwmon、HID、电源、场景、状态）
native_theme.py      全局 QSS 与自绘组件
native_brand.py      X99 电竞徽标（QPainter 唯一绘制源）
native_tray.py       状态栏托盘
native_battery.py    无线设备电量引擎（只读）
native_update.py     GitHub Release 检查 / 下载、捐赠名单、反馈链接（零 Qt 依赖）
native_hwinfo.py     WMI 硬件档案重采集与指纹比对
native_migrate.py    旧「X99控制台」目录一次性整合（备份配置 / 移回收站 / 改计划任务）
native_pawnio.py     LHM 驱动依赖检测 / PawnIO 官方包验签与静默安装
rgb.py / live_rgb.py / peripherals.py   三个硬件 worker
build_*.py           打包脚本   verify_*.py  验收脚本
assets/donate.jpg    捐赠收款码
docs/HARDWARE.md     硬件接入说明   docs/DONORS.md   公开捐赠名单（社区维护）
docs/screenshots/    脱敏界面截图   .github/ISSUE_TEMPLATE/  反馈与上榜模板
examples/            脱敏配置样例
```

项目早期曾有 Web/Node 版与 Qt 外壳版，当前客户端不依赖它们，相关历史文件未纳入本仓库。

## 隐私

- 不采集按键内容，不上传任何数据，不写注册表以外的系统配置。
- 网络访问只到 GitHub：启动/主动触发的「检查更新 / 下载新版本」，以及打开「捐赠名单 / 反馈问题」时读取公开的 `docs/DONORS.md` 与打开 Issue 页面。均为只读或用户主动跳转，**不上传任何本机硬件 / 配置 / 按键数据**。
- 仓库内 `examples/` 全是脱敏样例；README 里的界面图是脱敏重生成的截图，真实硬件档案、遥测历史、日志与 EXE 均被 `.gitignore` 排除。

## 捐赠

软件「设置关于」页内嵌支付宝 / 微信收款码（点击可放大），图片源文件为 `assets/donate.jpg`。捐赠名单见 [docs/DONORS.md](docs/DONORS.md) 与页内「捐赠名单」按钮。感谢支持。

## 许可

本项目采用 **GPL-3.0**（见 [LICENSE](LICENSE)）。随包第三方组件及其许可见 [NOTICE.md](NOTICE.md)。
