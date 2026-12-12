# 硬件接入说明

本控制台面向 X99 平台（如精粤 / JGINYUE X99M GAMING D3/ARGB 主板）本机硬件。
所有读写都在本地完成：不联网上传、不监听端口、不启动 Web 服务。

## 1. 目录

| 用途 | 路径 |
| --- | --- |
| 程序目录（只读） | 安装版 `%LOCALAPPDATA%\Programs\SYSTEM CONTROL`；源码版即项目目录 |
| 配置 / 历史 / 日志（可写） | 安装版 `%LOCALAPPDATA%\SYSTEM CONTROL`；源码版即项目目录 |
| X99 硬件监控数据 | `%LOCALAPPDATA%\SYSTEM CONTROL\data\hwmon.json`、`hwmon_cmd.json`、`hwmon_result.json` |

安装版首次启动会把随包配置复制到可写目录（`native_core._migrate_legacy`），**不覆盖**已有文件。
卸载只删除程序文件与快捷方式，保留个人配置。

## 2. 硬件监控（温度 / 转速 / 占空比）

由 X99 硬件监控程序写入 `hwmon.json`，控制台读取其中的温度、风扇转速数组与占空比数组；
调速指令写入 `hwmon_cmd.json`，结果由 `hwmon_result.json` 回报。对应代码：`native_core.py` 的
`F_HW` / `F_CMD` / `F_RES`、`AutoFan`、`Daemons`。

`X99硬件监控.exe` 与 LibreHardwareMonitorLib 等依赖已随安装包 / 单文件版内嵌
（`_vendor/hwmon/`）。首次启动若本机缺少守护程序，`native_core.ensure_hwmon_deployed()`
会把它复制到 `%LOCALAPPDATA%\SYSTEM CONTROL\hwmon\` 并创建 `data` 目录；守护程序会在其
父目录（`SYSTEM CONTROL`）下建 `data\` 写 `hwmon.json`，因此温度数据与配置全部统一。
**不再需要单独安装「X99控制台」**。已有本机组件时不会覆盖旧文件。

历史版本遗留的 `%LOCALAPPDATA%\X99控制台` 目录由 `native_migrate.py` 在首次启动时一次性整合：
结束旧监控进程 → 备份旧配置到 `data\legacy\` → 部署新数据源 → 把计划任务
「X99控制台-硬件监控」改名为「SYSTEM CONTROL-硬件监控」→ 把旧目录移入回收站（可恢复）。
`legacy-migration.json` 标记完成后不再重复；设置页提供手动重试入口。

- 智能风扇：按 `autofan.json` 的温度曲线（`[[温度, 占空比], ...]`）每若干秒计算目标占空比。
- 手动模式：占空比由用户在「散热控制」页直接下发。
- 主板默认：交回固件自动控制。

若监控程序未运行，「总览 / 散热」页会提示并可点「启动硬件监控」，其余页面仍可用。

### 2.1 PawnIO 驱动与「假成功」

X99 硬件监控使用 `LibreHardwareMonitorLib.dll` 0.9.5+，内核驱动已从 WinRing0 换成
**PawnIO**（官方签名安装包：<https://github.com/namazso/PawnIO.Setup/releases>，<https://pawnio.eu/>）。
驱动缺失时 `c.Open()` 会静默降级、不抛异常：监控进程存活、日志写「采集已启动」、
`hwmon.json` 每 2 秒刷新，但 `cpu_package` / `superio` / `fans` 全空；GPU 温度走
IGCL，仍正常显示，最容易误导排查。

- 控制台不再只看快照时间：`native_core.hwmon_health()` 校验是否至少枚举到一个
  CPU 或 Super I/O，并在状态变化时把枚举到的芯片、风扇、控制路数写入
  `native_client.log`；未枚举到时总览状态显示「监控假成功 · 未读到 CPU/风扇」。
- 「设置关于 → 数据源与兼容性」提供「检测 / 安装 PawnIO 驱动」：识别 LHM DLL
  依赖类型、检查服务与驱动文件，必要时从官方源下载并以管理员身份静默安装；
  退出码 `3010`（要求重启）按成功处理，绝大多数机器无需重启，重启监控即可。
- 安装包会在检测到 LHM 依赖 PawnIO 且本机缺驱动时引导安装；全新机器尚未部署 LHM DLL
  时也按依赖 PawnIO 处理，不会误判为「无需处理」。随包提供了官方签名安装包。

## 3. ARGB 灯效（USB HID）

- 设备：JIGUANG / JGINYUE ARGB V2，VID `0x1A86`，PID `0xE30B`。
- 报文：64 字节 HID 报告，协议参考 OpenRGB 的 `JGINYUEInternalUSBV2Controller`（GPL-2.0）。
- 区域编号：`4 / 8 / 16 / 32 / 64` 分别对应 4 个 ARGB 风扇接口与排针。
- 代码：`rgb.py` 负责固件模式写入；`native_core.RGB_PRESETS` 定义 33 组预设（真实固件 `mode` 编号 + 颜色 / 速度 / 亮度 / 方向）。

预设按「经典基础 / 动感追逐 / 氛围主题 / 节日限定」四个分类展示，选中状态与参数写入 `runtime_state.json`，重启后由 `restore_runtime()` 写回硬件。

## 4. 逐灯珠动态特效（CDC 串口 / Direct Mode）

- 先通过 HID 写 `MODE_DIRECT = 32` 进入直控，再由 CDC 串口逐帧写颜色。
- CDC 帧格式：`[16, 1, area, 32, n, 0, 0, 0, r, g, b, ...]`，RGB 数据从偏移 8 开始，每颗灯珠 3 字节。
- 指令文件 `live_cmd.json`，状态回报 `live_status.json`，守护进程为 `live_rgb.py`。
- 8 种软件效果（`comet / fire / twinkle / chase / rainbow / breath / sparkle / wave`）由 `live_rgb.render_effect()` 逐帧计算，界面里的 `EffectPreview` 复用同一算法做实时预览。

> Direct Mode 会独占 CDC 通道，与固件静态灯效互斥；关闭动态特效后回到固件模式即可。

## 5. 键鼠与无线设备电量

- `peripherals.py` 用 Windows Raw Input 统计按键次数与移动距离，只记录**数量**，不记录按键内容。
- `native_battery.py` 调用 `WirelessBattery.exe --list` / `--dump` 只读电量，不向设备写入；引擎文件在 `_battery/`，许可见 [NOTICE.md](../NOTICE.md)。

## 6. 电源计划

「硬件档案」页列出系统可用电源方案（含 GUID），点击即调用 `powercfg /setactive <guid>` 切换；当前方案高亮。切换记录保存在 `runtime_state.json`。

## 7. 系统指标

CPU / GPU / 内存 / 磁盘 / 网络等由 PowerShell 性能计数器采集（EncodedCommand，避免中文编码问题），刷新周期默认 2 秒，可在「设置关于」页改为 1 / 2 / 5 秒。

## 8. 常见问题

| 现象 | 处理 |
| --- | --- |
| 温度 / 转速显示 `--` | 启动本机 X99 硬件监控程序，确认 `hwmon.json` 在 `%LOCALAPPDATA%\SYSTEM CONTROL\data\` |
| 时间在刷新但 CPU/风扇是 `--`、GPU 却正常 | PawnIO 驱动缺失导致假成功；到「设置关于 → 数据源与兼容性」一键检测安装，再重启硬件监控 |
| 灯效按钮点了没反应 | 确认 USB HID `1A86:E30B` 已连接；检查 `native_client.log` |
| 动态特效无光 | 确认 CDC 串口号（默认 COM5），且没有其它灯控软件占用 Direct Mode |
| 托盘图标找不到 | Windows 11 会把新图标收进任务栏 `^` 溢出区，拖出来即可常驻 |
| 升级后设置丢失 | 配置在 `%LOCALAPPDATA%\SYSTEM CONTROL`，卸载不会删除；检查是否被安全软件清理 |

## 9. 免责声明

灯效 / 风扇控制会直接写入硬件。请确认参数在自己的设备允许范围内；本项目不对硬件损坏承担责任。
移植到非 X99 平台时，请按上述接口替换对应的数据层实现。
