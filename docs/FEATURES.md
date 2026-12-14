# AlphaBooth 功能清单与版本路线图

本文档定义 AlphaBooth 从现场可用最小闭环（MVP）到商业化增强版（V1 / V2）的完整功能范围。

---

## 阶段一：MVP（现场可交付最小闭环）

目标：满足单机触屏拍摄 + DNP 稳定出片 + iPad 独立分享台 + 100% 离线运行的婚礼与活动刚需。

### 1. 触屏拍摄端 (`/booth`)
- [x] 全屏待机页（活动标题、当前模板预览、点击任意处/开始按钮进入拍摄）
- [x] 隐藏后台入口（左上角 5 连击弹出 PIN 键盘，默认 `1234`，防宾客误触）
- [x] 镜像 MJPEG 实时取景流（低延迟、适配触控一体机横屏）
- [x] 可配置倒计时连拍与快门闪白动效（支持 1 张 / 3 张 / 4 张连拍）
- [x] 300 DPI 自动合成与成片预览
- [x] 选份打印（1~4 份可配）与实时打印进度反馈
- [x] 局域网本地二维码生成（零外网依赖，扫码直达 `/download/{session_id}`）
- [x] 30 秒无操作自动返回待机页（支持立即点击“完成”）

### 2. 模板与 300 DPI 合成引擎
- [x] 内置 3 套 300 DPI 打印模板：
  - `4x6_single`：4×6" 单张满幅（1800×1200 px）
  - `4x6_grid3`：4×6" 三宫格（1800×1200 px）
  - `2x6_strip4`：2×6" 四连拍双联自动裁切（1200×1800 px，左右双联各 600×1800 px）
- [x] 原子落盘策略（先写 `.tmp` 再 `os.replace`，杜绝半截坏图）
- [x] 三档产物同步输出：原始单张图 + 300 DPI 打印成片 + 600px iPad 轻量缩略图

### 3. iPad M1 独立分享台 (`/share`)
- [x] WebSocket 实时相册墙（拍完秒级推送 `session_ready`，无需手动刷新）
- [x] 600px 缩略图网格，保证百张以上活动照片依然流畅不爆内存
- [x] 大图预览弹窗 + 本地二维码扫码下载
- [x] 一键补打（直接提交至后端持久化打印队列，支持选择份数）
- [x] 离线邮箱 / WhatsApp 分享队列录入（写入 SQLite `share_queue`，断网可用）

### 4. 操作员后台 (`/admin`)
- [x] 系统健康总览：相机状态、DNP 打印机状态与余纸张数、磁盘剩余空间（<20GB 红色预警）
- [x] 局域网访问地址展示（方便现场 iPad 快速连接）
- [x] 活动管理与当前模板实时切换
- [x] 持久化打印队列监控（查看状态、错误原因、失败重试、排队取消）

### 5. 硬件抽象与现场运维
- [x] `CameraProvider` / `PrinterProvider` 抽象接口
- [x] 完整可运行 `MockCameraProvider` & `MockPrinterProvider`
- [x] Windows 实机对接骨架：`SonyCrSdkCameraProvider`（C++/CLI 或 ctypes 封装）与 `DnpWindowsPrinterProvider`（双打印机队列 + CyStat64 余纸查询）
- [x] 手机端零依赖离线下载页 `/download/{session_id}`

---

## 阶段二：V1（活动定制与商业增强）

目标：提升活动视觉定制能力、容灾效率与多渠道触达。

- [x] **36 款奢华婚礼高定相框预设 × 5 种全尺寸打印规格（180 种 300 DPI 离线组合）**：涵盖 Vogue 高定杂志、老钱家族徽章、法式花艺植物、盖茨比艺术装饰、极简画廊胶片、东方奢华婚宴 6 大系列，支持 4×6 横版单张、4×6 竖版杂志封面、4×6 三宫格、4×6 四宫格、2×6 双联自动裁切，并动态排版新人姓名、日期与徽章
- [x] **活动大厅 (`/launcher`) 与 4 步所见即所得筹备向导 (`/setup`)**：支持活动日期、Monogram 徽章、独立 Album 路径可写/磁盘检测、自动打印开关与联机试拍/试打自检
- [x] **奢华婚礼高定版双主题（暗夜黑金晚宴风 / 象牙白金草坪风）**：支持在 `/setup` 一键切换，WebSocket 实时联动 `/booth` 触屏端与 `/share` iPad 画廊，100% 离线零外部 CDN
- [x] **5 款影棚离线滤镜预设**：内置经典原色、Vogue 高定黑白胶片、暖调烛光婚礼、清透日系白皙、复古金标胶片，300 DPI 合成与实时预览同步生效
- [x] **自定义 PNG 透明相框（Overlay）上传与叠加**：支持在 `/setup` 与 `/admin` 上传 300 DPI PNG 透明前景框并实时叠加至成片
- [x] **离线队列自动补发 Worker（SMTP）**：配置 `ALPHABOOTH_SMTP_HOST` 后联网自动发送 `share_queue` 中的邮件并支持后台一键补发/重试
- [x] **活动归档一键导出（ZIP）**：活动结束一键打包全部 300 DPI 成片、可选相机原图与宾客名单 `shares.csv`
- [x] **Windows 一键安装与崩溃自启守护脚本**：提供 `scripts/install_windows.ps1` 与 `scripts/start_alphabooth.ps1`
- [x] **DNP DS-RX1HS Windows 实机 GDI 双队列打印与 CyStat64 余纸/状态码遥测**：已实现 `DnpWindowsPrinterProvider`
- [x] **Sony A7M4/A7M5 CrSDK C++ 桥接工程与 Python `ctypes` 适配**：已提供 `hardware/sony_crsdk_bridge/` CMake 工程与 `SonyCrSdkCameraProvider`
- [x] **可视化拖拽模板编辑器 (`/editor`)**：支持在 300 DPI 画布上拖拽移动、拉角缩放照片槽位并微调坐标，一键保存为自定义模板并支持 6 款 Wedding/Event/Party 排版风格、自定义字体与字号缩放

---

## 阶段三：V2（多玩法与规模化运营）

目标：拓展高客单价互动玩法与多机位管理。

- [x] **GIF / Boomerang 动图模式**：支持普通连拍自动附赠 Boomerang Ping-Pong 动图及 `/booth` 极速 4 连拍 Boomerang 模式，手机扫码页 `/download/{id}`、iPad `/share` 与活动 ZIP 归档全链路支持
- [ ] **绿幕抠图与 AI 风格化**（本地 GPU 可选 / 离线推理）：支持虚拟背景替换
- [x] **宾客手写签名与祝福涂鸦**：拍摄后在 `/booth` 触屏或 `/share` iPad（支持 Apple Pencil）上直接手写签名/涂鸦，无损烘焙进 300 DPI 打印成片与缩略图
- [x] **大屏实时投影轮播与背景音乐 (`/slideshow`)**：支持 HDMI 外接投影仪/LED 大屏全屏放映、Ken Burns 慢推镜动效、WebSocket 新拍照片秒级插播提示、扫码取图二维码、后台上传自定义 MP3/WAV/M4A 背景音乐及 100% 离线内置 Web Audio 婚礼钢琴曲
- [ ] **多机位集中监控**：多台 AlphaBooth 主机通过局域网汇总至总控面板，统一监控余纸与出片统计
- [x] **品牌数据分析报表 (`/analytics`)**：统计场次拍摄量、DNP 打印张数与成功率、Boomerang 动图占比、每小时拍摄热力柱状图、热门模板分布，支持一键导出 CSV 与打印 PDF 商业结案战报
