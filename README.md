# ESP32 物联网数据采集与记录管理系统

ESP32 在检测到人体运动后测量距离，按用户设定的范围决定是否显示提示文字。手机在同一局域网内修改参数，异网浏览器通过 Linux 服务器查看触发记录。项目用一块开发板验证了从传感器输入、现场配置到远程查询的完整过程。

[项目报告 PDF · 11 页](docs/ESP32项目报告与接线图.pdf) · [在线阅读报告](docs/report.md) · [接线图与引脚表](docs/wiring.md) · [实物复测清单](docs/validation.md)

## 一组实测数据

在[手机管理页](docs/figures/phone.webp)设置 **130～150 cm**，显示文字为 **Hello Handy!**。下图记录了同一组设置下的两次测量。

| 未命中 · 27.1 cm | 命中 · 132.8 cm |
| --- | --- |
| ![TFT 传感器页显示 OUTSIDE](docs/figures/sensor.jpg) | ![TFT 显示 Hello Handy!](docs/figures/display.jpg) |
| 距离低于下限，计入有效测距，保留传感器页。 | 距离落入区间，屏幕切换到文字页。触发距离取自下方记录。 |

![服务器显示本次开机触发一次、已入库一条](docs/figures/cloud-event.jpg)

服务器显示 **18:21:29** 发生一次人体感应事件，触发时开机 **44 分 13 秒**。本次开机触发 1 次，入库 1 条。页面顶部是最近一次上报的运行时长，和事件发生时刻分开统计。这组数据用于验证功能，不能据此估算测距误差或客流量。

## 数据如何流动

```mermaid
flowchart TD
  P["PIR 低到高"] --> M["ESP32 延时 100 ms 后测距"]
  S["HC-SR04 回波"] --> M
  M --> D{"距离有效且在区间内？"}
  K["矩阵键盘"] --> N["本地参数"]
  W["局域网手机"] <-->|"HTTP 配置与查询"| N
  N --> D
  D -->|"否"| L["更新测距结果或错误计数"]
  D -->|"是"| T["TFT 显示提示文字"]
  T --> Q["事件队列"]
  Q -->|"HTTPS"| A["Ubuntu 服务与 SQLite"]
  A --> R["异网浏览器查记录"]
```

| 代码入口 | 关键处理 |
| --- | --- |
| [设备固件](firmware/a1.txt) | Arduino C++ 与 FreeRTOS。预热 30 秒，PIR 重新拉低后才接受新的上升沿。命中后显示 12 秒，从命中算起 16 秒后才允许再次检测。 |
| [键盘与屏幕接线](docs/wiring.md) | ST7789 通过 SPI 显示，U8g2 提供中文字库。A、B 编辑上下限，# 清空，D 保存，* 取消，C 切换页面。 |
| [服务端](server/server.py) | 设备定期上报运行时长和显示次数。事件按设备、开机标识和序号去重，上传重试不会重复计数。 |
| [记录页面](server/dashboard.html) | 将本次开机的触发数、已入库数与历史记录分开展示。仅用于查询。 |

## 在电脑上运行测试

准备 Python 3.10 或更高版本及支持 C++17 的 g++，在仓库根目录执行以下命令。Windows 可将 `python3` 换成 `py -3`。

```bash
python3 tests/run_sensor.py
python3 tests/run_keypad.py
python3 server/test_server.py
```

- [计时测试](tests/run_sensor.py)从固件中提取传感器任务，用[模拟时钟和回波](tests/sensor_test.cpp)验证触发、超时、锁定和计时回绕。
- [键盘测试](tests/run_keypad.py)逐一模拟 16 个按键，重现第三、四列对调的现象，并检查 GPIO34 始终作为输入。
- [服务测试](server/test_server.py)使用临时 SQLite 数据库，验证权限、异常输入、重复和乱序上报，以及重启后的计数。

## 在原型上复现

1. 断电后按[接线图](docs/wiring.md)复接。HC-SR04 的 Echo 经分压接 D25，键盘 D34 经 10 kΩ 上拉到 3.3 V。用行列关系核对键盘方向。
2. 在 Arduino IDE 中使用 Arduino-ESP32 3.x 和 ESP32 Dev Module。安装 U8g2、Adafruit GFX Library、Adafruit ST7735 and ST7789 Library 及其依赖。按实际 Flash 容量选择能容纳固件的分区。
3. 在仓库外新建草稿，将 [a1.txt](firmware/a1.txt) 全文复制进去。填写 `NET_NAME`、`NET_PASS` 和至少 8 位的独立 `ADMIN_PASS`。保留默认管理密码时，设备会关闭管理页。保留示例云端配置可先单独测试本地功能。
4. 烧录后打开 115200 波特率串口。同一可信局域网的手机使用浏览器访问 TFT 显示的 HTTP 地址，以 `admin` 登录。设置下限 A 和上限 B，要求 2 ≤ A < B ≤ 400 cm。可在串口发送 `m` 做手动测距，再通过实际运动测试 PIR。
5. 根据[复测清单](docs/validation.md)检查区间判断、触发间隔和断网恢复。实物照片与联调数据来自原型。整理后的固件按最终行列固定映射，已做电脑模拟测试，尚未重新烧录验证。

## 连接自己的 Linux 服务

[服务程序](server/server.py)默认接收一台名为 `ESP32_001` 的设备。使用环境变量注入配置，真实凭据和数据库请保留在仓库外。

| 环境变量 | 用途 |
| --- | --- |
| `A1_TOKEN` | 设备上传令牌，使用 64 个小写十六进制字符，与固件 `CLOUD_TOKEN` 一致 |
| `A1_PASSWORD` | 云端只读账号 `viewer` 的独立密码，至少 16 个字符 |
| `A1_DB` | 可选，SQLite 文件路径，默认当前工作目录的 `a1.sqlite3` |
| `A1_DEVICE` | 可选，若修改需同步调整固件中的设备名 |

在 Linux 虚拟环境中设置好变量后，从仓库根目录运行下列命令。

```bash
cd server
python3 -m pip install gunicorn
gunicorn --bind 127.0.0.1:8765 --workers 1 --threads 4 server:app
```

另开终端执行 `curl http://127.0.0.1:8765/health`，预期返回 `{"ok":true}`。原型由 systemd 管理服务，通过 Caddy 在 443 端口提供 HTTPS。部署时使用可信证书，将请求反向代理到本机 8765，保持设备的局域网管理端口仅限内网访问。

将个人草稿里的 `CLOUD_URL` 改为自己的 HTTPS 地址，路径为 `/api/v1/report`，填入令牌后重新烧录。校时和心跳成功后，串口应显示 `Cloud heartbeat HTTP 200`。触发一次文字页，在云端根路径以 `viewer` 登录并核对事件序号、时间和距离。

## 当前边界

超声波回波来自波束内的目标，无法确认人员身份。同一人可能多次触发，锁定期也可能错过新的动作。上传队列保存在内存中，断电或队列满时可能丢失未上传的事件。原型以文字页绘制完成作为记录依据，未安装屏幕光学反馈传感器。

项目开发与排障使用了 AI 辅助。此目录提供脱敏固件、服务源码、文档和测试，未包含团队的部署凭据和生产数据库。
