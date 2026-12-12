# 第三方组件声明

本仓库 / 发行包随附以下第三方组件，均为**未修改的官方发布版本**，版权归各自作者所有。
本项目自身的源码采用 GPL-3.0（见 [LICENSE](LICENSE)）。

## Wireless-Device-Battery-Monitor

- 上游：<https://github.com/lanseria/Wireless-Device-Battery-Monitor>
- 作者：lanseria
- 许可：GPL-3.0-or-later（全文见 `_battery/LICENSE.txt`，与仓库根目录 `LICENSE` 相同）
- 随附：`_battery/WirelessBattery.exe`
- 用法：仅调用 `--list` / `--dump` 读取无线设备电量，**不向设备写入任何数据**；本控制台未修改其源码。

## HeadsetControl 4.3.0

- 上游：<https://github.com/Sapd/HeadsetControl>
- 许可：GNU GPL v3.0
- 随附：`_battery/headsetcontrol.exe`（官方 Release 资产 `headsetcontrol-windows-x86_64.exe` 原样附带）
- SHA-256：`e371da043710ddb8fc70af77f2ccad1cd03f8c6f49ba423e08764ad7a94a3c40`
- 对应源码：<https://github.com/Sapd/HeadsetControl/releases/tag/4.3.0>

## X99 硬件监控随包组件

- 随附：`_vendor/hwmon/`（`X99硬件监控.exe`、`LibreHardwareMonitorLib.dll`、`HidSharp.dll`、
  `DiskInfoToolkit.dll`、`RAMSPDToolkit-NDD.dll` 及三个 .NET 运行时程序集）
- LibreHardwareMonitor：<https://github.com/LibreHardwareMonitor/LibreHardwareMonitor>，
  许可 MPL-2.0（全文见 `_vendor/hwmon/LICENSE-LHM-MPL-2.0.txt`）
- HidSharp：<https://github.com/IntergatedCircuits/HidSharp>
- DiskInfoToolkit：<https://github.com/Git-Eugene/DiskInfoToolkit>
- RAMSPDToolkit：<https://github.com/Git-Eugene/RAMSPDToolkit>
- 完整说明见 `_vendor/hwmon/NOTICE.txt`；首次启动仅在缺少文件时才部署，不覆盖已有组件。

## PawnIO 2.2.0

- 上游：<https://github.com/namazso/PawnIO>
- 安装包：<https://github.com/namazso/PawnIO.Setup/releases/tag/2.2.0>
- 作者：namazso（签名 `CN=namazso.eu, E=admin@namazso.eu`）
- 许可：GPL-2.0（全文见 `_vendor/PAWNIO_COPYING.txt`）
- 随附：`_vendor/PawnIO_setup.exe`，官方签名版原样附带，SHA-256：
  `1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032`
- 用途：仅在本机 X99 硬件监控使用 LibreHardwareMonitor 0.9.5+ 且驱动缺失时，
  经用户勾选后提权静默安装；控制台不在后台自行安装驱动。

## PySide6 / Qt for Python

- 上游：<https://doc.qt.io/qtforpython/>
- 许可：LGPLv3 / GPL（按 Qt 官方许可条款）
- 源码运行：`pip install PySide6`；发行包由 PyInstaller 收集运行库。

## pyserial

- 上游：<https://github.com/pyserial/pyserial>
- 许可：BSD-3-Clause
- 用途：CDC 串口 Direct Mode 逐灯珠写入。

## hidapi / Python `hid` 绑定

- 上游：<https://github.com/libusb/hidapi>
- `_vendor/hid.cp313-win_amd64.pyd` 为 CPython 3.13 / Windows x64 的预编译绑定，
  用于访问 USB HID `1A86:E30B`。更换 Python 版本请从上游按其许可重新编译。

## 灯效协议与预设参考

- 固件报文协议参考 OpenRGB 的 `JGINYUEInternalUSBV2Controller`（GPL-2.0）。
- 灯效创意参考 OpenRGB、SignalRGB、WS2812FX、FastLED 等开源项目。
- 本仓库只使用公开的协议编号与效果算法思路，**未复制上述项目的源码**。

## 构建工具（不随发行包分发）

- PyInstaller：GPLv2（含 bootloader exception）。
- Inno Setup 6：<https://jrsoftware.org/isdl.php>，按其官方许可使用。

## 其它

- `assets/donate.jpg` 为作者提供的支付宝 / 微信收款码，仅用于软件「设置关于」页的捐赠展示。
- 仓库内 `examples/` 全部为脱敏样例，不含任何真实硬件档案、遥测历史或个人数据。
