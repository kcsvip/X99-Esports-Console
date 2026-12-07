# 脱敏配置样例

这里的文件**全部是占位样例**，不含任何真实硬件档案、主机名、用户名、遥测历史或日志。
真实配置由软件在本机自行生成并保存在 `%LOCALAPPDATA%\SYSTEM CONTROL\`，不进入 Git 仓库。

## 用法

把需要的样例复制到**项目根目录**并去掉 `.sample` 后缀，例如：

```bash
cp examples/hardware.sample.json hardware.json
cp examples/autofan.sample.json  autofan.json
cp examples/live_cmd.sample.json live_cmd.json
cp examples/native_prefs.sample.json native_prefs.json
cp examples/peripherals_config.sample.json peripherals_config.json
```

`build_installer.py` / `build_onefile.py` 会把根目录下这些 JSON 作为初始配置随包附带
（文件不存在时自动跳过，不影响构建）。安装版首次启动会把它们复制到可写数据目录，
**不会覆盖**用户已有配置。

| 样例 | 对应文件 | 作用 |
| --- | --- | --- |
| `hardware.sample.json` | `hardware.json` | 硬件档案（CPU / GPU / 主板 / 内存 / 磁盘 / 电源方案 / 传感器） |
| `autofan.sample.json` | `autofan.json` | 智能风扇曲线 |
| `live_cmd.sample.json` | `live_cmd.json` | Direct Mode 动态特效默认参数 |
| `native_prefs.sample.json` | `native_prefs.json` | 界面偏好（刷新周期、强调色、历史范围、自动更新开关） |
| `peripherals_config.sample.json` | `peripherals_config.json` | 键鼠统计开关 |

字段含义见 [docs/HARDWARE.md](../docs/HARDWARE.md)。
