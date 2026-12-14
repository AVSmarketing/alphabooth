# AlphaBooth

**AlphaBooth** 是一款面向婚礼与商业活动现场的 **100% 离线优先（Offline-First）Photobooth 系统**。系统专为高并发、无外网或弱网环境下的高可靠运行而设计，兼顾 Windows 触屏拍摄一体机的低资源占用（8GB RAM / 256GB SSD）与 iPad 独立分享台的流畅局域网协作。

---

## 目标硬件拓扑

```text
+-------------------------------+          USB-C (PC Remote / Sony CrSDK)
|  Sony A7M4 / A7M5 主相机       | <------------------------------------+
+-------------------------------+                                      |
                                                                       v
+-------------------------------+   USB (DNP 4x6 / 2x6 队列)  +----------------------------------+
|  DNP DS-RX1HS 热升华打印机     | <-------------------------- |  Windows 触控一体机               |
|  (4x6 单张 / 2x6 双联自动裁切) |                             |  i5 / 8GB RAM / 256GB SSD        |
+-------------------------------+                             |  - FastAPI + SQLite WAL 后端      |
                                                              |  - Edge Kiosk (/booth, /admin)  |
                                                              +----------------+-----------------+
                                                                               |
                                                                     现场便携路由器 (LAN)
                                                                               |
                                                        +----------------------+----------------------+
                                                        |                                             |
                                                        v                                             v
                                         +-----------------------------+               +-----------------------------+
                                         |  iPad M1 独立分享台          |               |  宾客手机 (扫码直连局域网)   |
                                         |  Safari / PWA (/share)      |               |  /download/{session_id}     |
                                         |  选片 / 扫码 / 补打 / 队列   |               |  离线原图保存                |
                                         +-----------------------------+               +-----------------------------+
```

---

## 核心设计原则

1. **100% 离线优先（Offline-First）**：拍摄、300 DPI 合成、DNP 打印、iPad 选片墙、局域网扫码下载均不依赖互联网；零外部 CDN、零在线字体、二维码全本地离线生成；邮件 / WhatsApp 分享自动进入 SQLite 离线队列，联网后补发。
2. **现场防故障与原子落盘**：所有照片先写临时文件再原子 `os.replace` 落盘；打印队列持久化在 SQLite WAL 中，进程重启不丢任务；磁盘可用空间低于 20GB 自动触发预警。
3. **8GB RAM 友好**：严格限制并发合成与内存缓存，同时输出原图、300 DPI 打印成片与 600px iPad 轻量缩略图，避免浏览器和后端 OOM。
4. **硬件抽象与 Mock-First**：通过 `CameraProvider` 与 `PrinterProvider` 解耦硬件，默认内置可完整运行的 `MockCameraProvider`（含 MJPEG 实时取景与测试样张）与 `MockPrinterProvider`，无实机即可全链路开发与测试。

---

## 目录结构

```text
alphabooth/
├── docs/
│   ├── FEATURES.md                # MVP / V1 / V2 功能清单与路线图
│   ├── PROJECT_RULES.md           # 离线优先、内存/磁盘规范、Mock-First 与 Git 规范
│   └── MVP_PRD_ARCHITECTURE.md    # 用户流程、架构图、SQLite 模型与 API/WS 契约
├── backend/                       # Python 3.12 + FastAPI + SQLite WAL + Pillow + WebSocket
│   ├── app/
│   │   ├── hardware/              # CameraProvider / PrinterProvider (Mock + Windows 骨架)
│   │   ├── services/              # 300 DPI 合成引擎、打印队列 Worker、健康巡检
│   │   ├── api/                   # REST API、WebSocket 广播与手机下载页
│   │   ├── config.py              # 环境变量与路径配置
│   │   ├── database.py            # SQLite WAL 初始化与预置数据
│   │   └── main.py                # FastAPI 应用入口与静态资源托管
│   ├── tests/                     # pytest 端到端测试
│   └── requirements.txt
├── frontend/                      # React + TypeScript (strict) + Vite (奢华婚礼高定 UI，零外部 CDN)
│   ├── src/
│   │   ├── pages/                 # /launcher 活动大厅、/setup 4步筹备向导、/booth 拍摄端、/share 分享台、/admin 后台
│   │   ├── components/            # 离线二维码、高定 SVG 饰件等组件
│   │   └── api/                   # REST & WebSocket 客户端
│   └── package.json
├── scripts/                       # Windows 一键安装 (install_windows.ps1) 与崩溃守护启动 (start_alphabooth.ps1)
└── hardware/
    ├── README.md                  # Windows Sony CrSDK、DNP DS-RX1HS 双队列与 Edge Kiosk 部署指南
    └── sony_crsdk_bridge/         # Sony CrSDK C++ C-ABI 桥接工程 (CMakeLists.txt + .h/.cpp)
```

---

## Mock 模式快速启动

默认配置下无需连接相机与打印机即可启动完整体验（内置 MJPEG 实时取景流与模拟热升华打印）。

### 1. 启动后端（FastAPI）

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. 启动前端开发服务器（Vite）

```bash
cd frontend
npm install
npm run dev
```

打开浏览器访问：
- **活动大厅**：`http://localhost:5173/launcher`（查看/新建活动、管理独立 Album 目录）
- **4 步筹备向导**：`http://localhost:5173/setup`（活动名/日期/徽章、Album 路径检测、打印规格、PNG 相框、自动打印与联机试拍试打）
- **触屏拍摄端**：`http://localhost:5173/booth`（左上角快速 5 连击输入 PIN `1234` 进入后台）
- **iPad 分享台**：`http://localhost:5173/share`
- **操作员后台**：`http://localhost:5173/admin`

### 3. 生产单端口模式（后端托管前端构建产物）

```bash
cd frontend && npm run build
cd ../backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
```

局域网内 iPad 或宾客手机可直接通过 `http://<主机局域网IP>:8000/share` 与 `http://<主机局域网IP>:8000/download/{session_id}` 访问。

### 4. 运行后端端到端测试

```bash
cd backend
pytest -v
```

---

## 相关文档

- [功能清单与路线图](docs/FEATURES.md)
- [项目工程规范与红线](docs/PROJECT_RULES.md)
- [MVP PRD 与技术架构](docs/MVP_PRD_ARCHITECTURE.md)
- [Windows 硬件适配与现场部署指引](hardware/README.md)
