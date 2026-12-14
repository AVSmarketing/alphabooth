# AlphaBooth MVP PRD 与技术架构设计

---

## 1. 核心用户流程

### 1.1 宾客拍摄与出片流程（Windows 触屏 `/booth`）

```mermaid
flowchart LR
    A[待机页 Idle] -->|点击开始| B[MJPEG 实时取景]
    B -->|3-2-1 倒计时 + 闪白| C[连拍 1~N 张]
    C -->|原子落盘| D[300 DPI Pillow 合成]
    D -->|同步生成 600px 缩略图| E[成片预览页]
    E -->|选份 1~4 份| F[提交打印队列 -> DNP 出片]
    E -->|手机扫描本地二维码| G[局域网下载页 /download/id]
    E -->|30 秒无操作或点完成| A
    D -.->|WebSocket session_ready| H[iPad 分享台 /share]
```

### 1.2 iPad M1 独立分享台流程（`/share`）
1. iPad 通过便携路由器接入主机局域网，Safari 打开 `http://<主机IP>:8000/share`（支持添加至主屏幕作为离线 PWA）。
2. 页面加载近期场次缩略图（600px），同时建立 `ws://<主机IP>:8000/ws/events` 持久连接（断线自动重连）。
3. 宾客拍完后，iPad 相册墙自动将最新成片插入顶部。
4. 宾客点击任意照片：
   - 弹出高清预览与本地离线二维码（扫码保存原图）；
   - 点击“补打”可选择份数直接推入 DNP 打印队列；
   - 输入邮箱或 WhatsApp 号码可加入 SQLite 离线分享队列。

### 1.3 操作员后台流程（`/admin`）
- 可通过 `/booth` 左上角连续点击 5 次并输入 PIN（默认 `1234`）进入，或在任意局域网设备直接访问 `/admin`。
- 实时查看相机连接状态、DNP 打印机状态与余纸数、磁盘剩余空间（<20GB 红色警告）、局域网接入地址。
- 一键切换当前活动与 300 DPI 打印模板（`4x6_single` / `4x6_grid3` / `2x6_strip4`）。
- 监控实时打印队列，对失败任务执行“重试”，对排队任务执行“取消”。

---

## 2. 系统技术架构

```mermaid
flowchart TB
    subgraph Clients["现场客户端 (零外网依赖)"]
        Booth["Edge Kiosk (/booth)\n触屏拍摄与本地二维码"]
        Share["iPad M1 Safari (/share)\n实时相册墙 / 补打 / 分享队列"]
        Admin["操作员后台 (/admin)\n健康监控 / 模板 / 打印队列"]
        Phone["宾客手机 (/download/{id})\n扫码直接保存原图"]
    end

    subgraph Backend["Windows 本地服务 (Python 3.12 + FastAPI)"]
        API["REST API & Static Hosting"]
        WS["WebSocket Hub (/ws/events)"]
        Compositor["300 DPI Pillow 合成引擎\n原图 + 打印成片 + 600px 缩略图"]
        PrintWorker["异步持久化打印队列 Worker"]
        DB[("SQLite (WAL 模式)\ndata/alphabooth.db")]
        FS[("本地原子存储\ndata/sessions/{id}/")]
    end

    subgraph HAL["硬件抽象层 (Mock-First)"]
        Cam["CameraProvider\nMock / SonyCrSdk"]
        Prt["PrinterProvider\nMock / DnpWindows"]
    end

    Booth & Share & Admin & Phone --> API
    Booth & Share & Admin <--> WS
    API --> Compositor & DB & FS
    Compositor --> FS
    Compositor --> WS
    API --> PrintWorker
    PrintWorker <--> DB
    PrintWorker --> Prt
    PrintWorker --> WS
    API --> Cam
```

---

## 3. SQLite 数据模型（WAL 模式）

数据库路径：`data/alphabooth.db`（开启 `journal_mode=WAL`、`foreign_keys=ON`、`busy_timeout=5000`）。

| 表名 | 核心字段 | 说明 |
| :--- | :--- | :--- |
| `templates` | `id (PK)`, `name`, `layout_type`, `paper_size`, `shot_count`, `canvas_width`, `canvas_height`, `dpi`, `slots_json`, `accent_color`, `footer_text`, `is_builtin`, `created_at` | 预置 `4x6_single`、`4x6_grid3`、`2x6_strip4` 三套 300 DPI 模板 |
| `events` | `id (PK)`, `name`, `slug`, `active_template_id (FK)`, `is_active`, `countdown_seconds`, `max_copies`, `created_at` | 活动配置，保证仅有一个 `is_active = 1` 的当前活动 |
| `sessions` | `id (PK)`, `event_id (FK)`, `template_id (FK)`, `status`, `raw_files_json`, `composite_path`, `thumb_path`, `created_at` | 单次拍摄场次，状态：`capturing` / `compositing` / `ready` / `failed` |
| `print_jobs` | `id (PK)`, `session_id (FK)`, `printer_profile`, `copies`, `status`, `error_message`, `attempts`, `created_at`, `updated_at` | 持久化打印任务，`printer_profile` 为 `4x6` 或 `2x6_cut`，状态：`queued` / `printing` / `completed` / `failed` / `cancelled` |
| `share_queue` | `id (PK)`, `session_id (FK)`, `channel`, `recipient`, `status`, `error_message`, `created_at`, `updated_at` | 离线分享队列，`channel` 为 `email` 或 `whatsapp`，状态：`pending` / `sent` / `failed` |

---

## 4. 目录与文件存储规划

```text
data/
├── alphabooth.db                  # SQLite 主库 (WAL)
└── sessions/
    └── <session_id>/
        ├── raw_01.jpg             # 相机原图 1..N（原子写入）
        ├── raw_02.jpg
        ├── composite_300dpi.jpg   # 300 DPI 打印与下载成片
        └── thumb_600px.jpg        # 600px iPad 列表轻量缩略图
```

---

## 5. REST API 与 WebSocket 契约

### 5.1 系统与健康检查
- `GET /api/health`
  - 返回相机状态、打印机状态及剩余纸张、磁盘可用 GB 与 `low_disk_warning`（`< 20.0 GB`）、本机局域网 URL 列表、当前激活活动与模板。
- `POST /api/admin/verify-pin`
  - 请求：`{ "pin": "1234" }`，校验后台 PIN 码。

### 5.2 活动与模板管理
- `GET /api/templates` — 获取全部 300 DPI 模板定义
- `GET /api/events` — 获取活动列表
- `POST /api/events` — 新建活动
- `PATCH /api/events/{event_id}` — 更新活动名称、模板、倒计时秒数或最大打印份数
- `POST /api/events/{event_id}/activate` — 切换为当前现场活动（广播 `event_updated`）

### 5.3 相机取景与拍摄场次
- `GET /api/camera/liveview` — MJPEG 实时取景流（`multipart/x-mixed-replace; boundary=frame`）
- `POST /api/sessions/start` — 基于当前活动与模板创建拍摄场次（返回 `session_id` 与模板 `shot_count`）
- `POST /api/sessions/{session_id}/capture` — 触发单次快门并原子落盘 `raw_XX.jpg`
- `POST /api/sessions/{session_id}/finalize` — 执行 300 DPI 合成并生成 600px 缩略图，更新状态为 `ready`，通过 WebSocket 广播 `session_ready`
- `GET /api/sessions?limit=50` — 获取近期已就绪场次列表（按时间倒序）
- `GET /api/sessions/{session_id}` — 获取单场次详情
- `GET /api/sessions/{session_id}/image` — 获取 300 DPI 成片（支持 `?download=1` 触发浏览器下载）
- `GET /api/sessions/{session_id}/thumb` — 获取 600px 轻量缩略图
- `GET /download/{session_id}` — 宾客手机扫码落地页（纯内联离线 HTML，零外网资源）

### 5.4 打印队列
- `POST /api/print-jobs` — 提交打印任务 `{ "session_id": "...", "copies": 1 }`，自动根据模板 `paper_size` 路由至 `4x6` 或 `2x6_cut` 队列
- `GET /api/print-jobs?limit=50` — 查询打印任务列表
- `POST /api/print-jobs/{job_id}/retry` — 将失败或取消的任务重新置为 `queued`
- `POST /api/print-jobs/{job_id}/cancel` — 取消尚未开始打印的 `queued` 任务

### 5.5 离线分享队列
- `POST /api/shares` — 写入离线分享队列 `{ "session_id": "...", "channel": "email", "recipient": "guest@example.com" }`
- `GET /api/shares?limit=50` — 查询离线分享队列记录

### 5.6 WebSocket 事件协议（`WS /ws/events`）
所有推送均为 JSON：`{ "type": "<event_type>", "payload": { ... } }`
- `session_ready`：新场次 300 DPI 合成完毕，携带场次摘要与缩略图路径，iPad `/share` 收到后即时置顶展示。
- `print_job_updated`：打印任务状态流转（`queued` -> `printing` -> `completed` / `failed` / `cancelled`），`/booth` 与 `/admin` 实时同步。
- `event_updated`：操作员切换活动或模板后通知 `/booth` 刷新配置。

---

## 6. Windows 硬件适配路线

1. **相机（Sony A7M4 / A7M5）**：
   - 切换环境变量 `ALPHABOOTH_CAMERA_PROVIDER=sony_crsdk`。
   - 通过 Sony Camera Remote SDK（CrSDK）原生 C++ 动态库封装桥接层，经由 USB-C PC Remote 模式拉取 LiveView JPEG 帧与高分辨率成片，并由 `SonyCrSdkCameraProvider` 调用。
2. **打印机（DNP DS-RX1HS）**：
   - 切换环境变量 `ALPHABOOTH_PRINTER_PROVIDER=dnp_windows`。
   - 在 Windows 打印机管理中为同一台物理 DS-RX1HS 安装两个逻辑打印队列：
     - `DNP_RX1HS_4x6`（4×6" 标准不裁切）
     - `DNP_RX1HS_2x6_Cut`（4×6" 开启 2-inch Cut 双联自动裁切）
   - `DnpWindowsPrinterProvider` 根据任务 `printer_profile` 将 300 DPI 位图定向发送至对应队列，并通过 `CyStat64.dll` 查询剩余纸张数与打印机健康状态。
3. **触屏一体机运行形态**：
   - 开机自启脚本拉起 FastAPI 本地服务（`0.0.0.0:8000`），并延迟 2 秒以 Microsoft Edge Kiosk 全屏无边框模式打开 `http://127.0.0.1:8000/booth`。
