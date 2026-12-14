# AlphaBooth Windows 现场硬件部署与适配指引

本指南用于在 **Windows i5 / 8GB RAM / 256GB SSD 触控一体机** 上部署实机硬件环境，将 Mock 模式切换为 **Sony A7M4 / A7M5 + DNP DS-RX1HS + Edge Kiosk 全屏触控模式**。

> **重要**：所有厂商专有 SDK 二进制文件（Sony CrSDK 与 DNP CyStat64）受厂商协议约束，严禁提交至 Git 仓库（已在 `.gitignore` 中排除），请按下方目录放置于现场主机本地。

---

## 1. Sony A7M4 / A7M5（Sony Camera Remote SDK 接入）

### 1.1 相机端设置
1. 使用带数据传输功能的 USB-C 线连接主机原生 USB 3.0+ 接口（避免使用廉价无源 Hub）。
2. 相机菜单设置：
   - **网络 / 传输 → PC 遥控功能 → PC 遥控**：`开`
   - **PC 遥控连接方式**：`USB`
   - **静止图像保存目的地**：`仅 PC` 或 `PC + 拍摄设备`（推荐 `PC + 拍摄设备`，SD 卡同步留底防丢片）
   - **USB 连接模式**：`PC 遥控`
   - **自动关机温度**：`高`（婚礼/商业活动长时间取景防过热关机）
   - **节电开始时间**：`关`（配合假电池/常电适配器使用）

### 1.2 CrSDK 二进制放置路径与桥接 DLL 编译
从 Sony 开发者官网下载 **Sony Camera Remote SDK (Windows x64)**，将厂商头文件与库文件放入本地目录（已被 `.gitignore` 忽略，不入 Git）：

```text
hardware/sony_crsdk/
├── bin/
│   ├── Cr_Core.dll
│   ├── CrAdapter/
│   │   └── Cr_PTP_USB.dll
│   └── alphabooth_sony_bridge.dll   # 由下方 CMake 工程编译生成
├── include/                         # 放置 CameraRemote_SDK.h 等 Sony 头文件
└── lib/                             # 放置 Cr_Core.lib
```

在 Windows 上使用 Visual Studio 2022 + CMake 一键编译 `hardware/sony_crsdk_bridge/`：
```powershell
cd C:\alphabooth\hardware\sony_crsdk_bridge
cmake -B build -A x64
cmake --build build --config Release
```
编译完成后会自动在 `hardware/sony_crsdk/bin/` 生成 `alphabooth_sony_bridge.dll`，随后直接启用 Sony Provider 即可。

### 1.3 启用 Sony Provider
设置环境变量：
```powershell
$env:ALPHABOOTH_CAMERA_PROVIDER = "sony_crsdk"
$env:ALPHABOOTH_SONY_CRSDK_DLL = "C:\alphabooth\hardware\sony_crsdk\bin\alphabooth_sony_bridge.dll"
```

---

## 2. DNP DS-RX1HS 热升华打印机（双队列 + CyStat64 监控）

为了同时支持 **4×6" 单张满幅** 与 **2×6" 双联自动裁切** 且无需人工切驱动参数，在 Windows 中为同一台 USB 连接的 DNP DS-RX1HS 安装 **两个逻辑打印队列**：

### 2.1 安装官方驱动与创建双队列
1. 安装 DNP 官方 Windows 驱动（DS-RX1HS Driver）。
2. 打开 **控制面板 → 设备和打印机**，在同一个 USB 端口下添加两个打印机实例：
   - **队列 A**：命名为 `DNP_RX1HS_4x6`
     - 打印首选项 → 纸张尺寸：`PR (4x6)`
     - 2-inch Cut（2 英寸裁切）：**关闭 (Disable)**
     - 色彩管理：根据现场纸张校色 ICC 或选择 DNP 默认 vivid 曲线
   - **队列 B**：命名为 `DNP_RX1HS_2x6_Cut`
     - 打印首选项 → 纸张尺寸：`PR (4x6)`
     - 2-inch Cut（2 英寸裁切）：**开启 (Enable)**（将 1200×1800 @ 300 DPI 双联图自动从中间裁切为两张 2×6" 纸条）

### 2.2 CyStat64 余纸与状态监控
将 DNP 官方 `CyStat64.dll` 放置于：
```text
hardware/dnp_sdk/bin/CyStat64.dll
```
并在 Windows 后端虚拟环境中安装 `pywin32`：
```powershell
pip install pywin32
```

### 2.3 启用 DNP Provider
```powershell
$env:ALPHABOOTH_PRINTER_PROVIDER = "dnp_windows"
$env:ALPHABOOTH_DNP_QUEUE_4X6 = "DNP_RX1HS_4x6"
$env:ALPHABOOTH_DNP_QUEUE_2X6_CUT = "DNP_RX1HS_2x6_Cut"
```

---

## 3. 现场便携路由器局域网与防火墙配置

1. 使用便携千兆路由器（如 GL.iNet）建立独立现场 Wi-Fi（例如 `AlphaBooth-LAN`），**无需连接外网**。
2. 建议在路由器 DHCP 中为 Windows 触屏主机绑定固定局域网 IP（例如 `192.168.8.100`）。
3. 在 Windows 防火墙放行 TCP `8000` 端口（仅限专用网络/局域网）：
   ```powershell
   New-NetFirewallRule -DisplayName "AlphaBooth Local Server" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
   ```
4. **iPad M1 独立分享台**：连接同一 Wi-Fi，在 Safari 打开 `http://192.168.8.100:8000/share`，点击“分享 → 添加到主屏幕”即可全屏无地址栏运行。

---

## 4. Windows Edge Kiosk 开机自启脚本

先构建前端静态资源（使后端单端口 `8000` 托管全部页面与 API）：
```powershell
cd C:\alphabooth\frontend
npm install
npm run build
```

创建现场启动脚本 `start_alphabooth.ps1`（可放入 Windows `shell:startup`）：

```powershell
# 1. 启动 AlphaBooth FastAPI 离线服务（后台窗口）
$env:ALPHABOOTH_ADMIN_PIN = "1234"
$env:ALPHABOOTH_DISK_WARNING_GB = "20.0"

Start-Process -FilePath "C:\alphabooth\backend\.venv\Scripts\uvicorn.exe" `
  -ArgumentList "app.main:app --host 0.0.0.0 --port 8000" `
  -WorkingDirectory "C:\alphabooth\backend" `
  -WindowStyle Minimized

# 2. 等待服务就绪
Start-Sleep -Seconds 3

# 3. 以 Microsoft Edge Kiosk 全屏无边框模式打开触屏拍摄端
$edgePath = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
Start-Process -FilePath $edgePath `
  -ArgumentList "--kiosk http://127.0.0.1:8000/booth --edge-kiosk-type=fullscreen --no-first-run --disable-pinch --overscroll-history-navigation=0"
```

> 现场维护提示：在 Edge Kiosk 全屏界面下，连续点击屏幕 **左上角 5 次** 并输入管理员 PIN（默认 `1234`）即可进入 `/admin` 控制台查看余纸、磁盘空间、切换模板或重试打印任务。
