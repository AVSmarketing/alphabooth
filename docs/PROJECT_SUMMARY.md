# AlphaBooth 奢华婚礼 / 商业活动 Photobooth 项目总览与交付总结

> **GitHub 仓库**：[AVSmarketing/alphabooth](https://github.com/AVSmarketing/alphabooth)（`main` 分支）  
> **核心定位**：100% 离线优先（Offline-First）、低资源占用（Windows i5 / 8GB RAM / 256GB SSD 稳定运行，同时完美支持 macOS 本地运行）、奢华婚礼与商业品牌活动专用 Photobooth 系统。

---

## 1. 硬件拓扑与系统架构

```mermaid
flowchart LR
    Cam["Sony A7M4 / A7M5<br/>(USB-C PC Remote / CrSDK)"] --> Host["主机 / 触屏一体机<br/>FastAPI + SQLite WAL + Pillow 300 DPI"]
    Host --> Prt["DNP DS-RX1HS 热升华打印机<br/>(4×6 单张 / 2×6 双联自动裁切 + CyStat64 余纸)"]
    Host --> Booth["/booth 触屏拍摄端<br/>(Edge Kiosk / 镜像取景 / 倒计时连拍)"]
    Host --> Screen["/slideshow 大屏实时投影<br/>(HDMI 外接投影 / LED 大屏 + 离线/自定义 BGM)"]
    Host -- "局域网 Wi-Fi + WebSocket" --> iPad["iPad M1 独立分享台 (/share)<br/>实时画廊 / 补打 / 手写签名 / 离线队列"]
    Host -- "局域网二维码" --> Phone["宾客手机 (/download/{id})<br/>零外网直下 300 DPI 原图 + Boomerang GIF"]
```

- **离线优先红线**：前端零外部 CDN、零 Google Fonts、零在线二维码或音频接口；SQLite 全程开启 WAL 模式；所有图片/音频写入均采用 `.tmp` → `os.replace` 原子落盘，避免现场断电产生坏图；内置 `< 20 GB` SSD 剩余空间红色预警。

---

## 2. 已交付全功能页面地图（8 大模块）

| 路由 | 模块名称 | 核心能力 |
| :--- | :--- | :--- |
| `/launcher` | **活动大厅** | 多活动项目卡片管理、相册路径与余纸/相机/磁盘健康一目了然、一键进入筹备/拍摄/投影/战报/编辑器 |
| `/setup` | **4 步所见即所得筹备向导** | ① 活动名称/日期/Monogram/独立相册路径检测 & 6 种打印尺寸；② 36 款奢华相框 + 6 款 Wedding/Event/Party 文字排版 + 5 套跨平台字体 + 字号滑块 + 双主题 + 5 款滤镜 + 自定义 PNG 透明相框；③ 倒计时/自动打印/不限份数策略；④ 相机试拍 + DNP 试打 + iPad 扫码联机自检 |
| `/booth` | **触屏拍摄端** | 暗夜黑金 / 象牙白金双主题、左上角 5 连击 + PIN 隐藏后台、镜像 MJPEG 实时取景、普通连拍 + **Boomerang 极速 4 连拍**、宾客手写签名/祝福、不限份数打印、本地二维码下载、自动回首页 |
| `/share` | **iPad M1 独立分享台** | WebSocket 毫秒级实时相册墙、600px 轻量缩略图网格、大图与 Boomerang GIF 切换、Apple Pencil / 触屏手写签名、不限份数一键补打、离线 Email / WhatsApp 分享队列 |
| `/slideshow` | **大屏实时投影与背景音乐** | HDMI 外接投影仪 / LED 大屏全屏放映、Ken Burns 慢推镜动效、WebSocket 新拍/签名秒级插播提示（`JUST CAPTURED`）、照片/GIF 切换、角落扫码取图二维码、3 秒自动隐藏悬浮 HUD、支持上传 MP3/WAV/M4A 或播放 **100% 离线 Web Audio 婚礼钢琴合成曲** |
| `/editor` | **可视化拖拽模板编辑器** | 300 DPI 精准画布（4×6 横版 `1800×1200` / 竖版 `1200×1800`）、鼠标/触控拖拽移动槽位（10px 自动吸附）、拉动右下角自由缩放、像素级坐标与连拍号微调、一键保存至本地 SQLite 模板库并在全局通用 |
| `/analytics` | **商业活动数据战报中心** | 支持按单场或全部活动实时聚合：总拍摄组数、Boomerang 占比、DNP 累计打印张数与成功率、数字分享留资与去重人数、预估触达人次、分时段热力柱状图、热门模板分布；支持**一键导出 UTF-8 CSV** 与 **打印 / 保存 PDF 结案战报** |
| `/admin` | **操作员后台** | 相机/打印机/余纸/磁盘/局域网地址监控、自定义 PNG 透明相框管理、大屏投影 BGM 上传试听、一键导出活动 `export.zip`（含 300 DPI 成片 + Boomerang GIF + 可选原图 + `shares.csv`）、SQLite 打印队列重试/取消、SMTP 离线邮件队列一键补发 |

---

## 3. 300 DPI 合成引擎与视觉定制能力

- **6 套内置 300 DPI 规格 + 无限自定义拖拽模板**：
  - `4x6_single`（4×6 横版单张 `1800×1200`）
  - `4x6_portrait`（4×6 竖版杂志封面 `1200×1800`）
  - `4x6_portrait_dual`（4×6 竖版上下双图 `1200×1800`，2 连拍）
  - `4x6_grid3`（4×6 时尚三宫格 `1800×1200`，3 连拍）
  - `4x6_grid4`（4×6 经典四宫格 `1800×1200`，4 连拍）
  - `2x6_strip4`（2×6 四连拍双联自动裁切 `1200×1800`，4 连拍）
- **36 款奢华相框预设 × 8 类独立架构装饰**：涵盖 Vogue 高定杂志、老钱家族徽章、法式花艺植物、盖茨比艺术装饰、极简画廊胶片、东方奢华婚宴 6 大系列；配备太阳放射角、花艺枝蔓圆弧、中式双层回字纹、35mm 胶片齿孔、金缮斜纹星光、皇家珍珠点珠等差异化矢量架构。
- **6 款场景化标题与日期排版（Wedding / Event / Party Feel）+ 自定义字体与字号**：
  - **Wedding Feel**：浪漫婚礼居中花艺、高定婚礼杂志封面
  - **Event Feel**：商务活动品牌左对齐（左侧竖条 + 右侧日期胶囊）、盛典晚宴鎏金铭牌
  - **Party Feel**：派对狂欢星光撞色、复古胶片派对日期印章
  - 完整适配 **macOS / Windows / Linux** 原生 TrueType 字体（`Didot`、`SnellRoundhand`、`HelveticaNeue`、`Futura`、`PingFang / 微软雅黑` 等），支持 `70% ~ 180%` 实时字号滑块缩放。
- **互动增强**：5 款影棚离线滤镜、自动生成 Boomerang Ping-Pong GIF、触屏/Apple Pencil 手写签名无损烘焙至 300 DPI 打印图（同时保留无签名原底图）。

---

## 4. 硬件适配与跨平台一键部署

- **实机硬件适配**：
  - **DNP DS-RX1HS**：`DnpWindowsPrinterProvider`（Windows GDI 300 DPI 双队列打印 + `CyStat64.dll` 余纸/错误码遥测）。
  - **Sony A7M4 / A7M5**：`hardware/sony_crsdk_bridge/` CMake C++ C-ABI 桥接工程 + `SonyCrSdkCameraProvider` `ctypes` 适配；无硬件时自动无缝运行 `MockCameraProvider` & `MockPrinterProvider`。
- **一键安装与启动脚本**：
  - **macOS / Linux**：
    ```bash
    git clone https://github.com/AVSmarketing/alphabooth.git
    cd alphabooth
    ./scripts/start_mac.sh
    ```
    （已兼容 Python 3.12 ~ 3.14 预编译包，自动拉起前端构建、后端服务并打开浏览器）
  - **Windows 触屏一体机**：
    ```powershell
    .\scripts\install_windows.ps1
    .\scripts\start_alphabooth.ps1
    ```

---

## 5. 质量验证与后续待办路线图

- **测试验证**：后端 `pytest -v` **17 / 17 全部通过**（覆盖拍摄/合成/缩略图/GIF/签名/打印队列/SMTP 队列/PNG 覆盖/ZIP 归档/36 款相框/BGM 音频流/商业数据战报/自定义拖拽模板/DNP 与 Sony 硬件适配器）；前端 `tsc -b && vite build` 零错误通过。
- **当前进度**：**MVP（100% 完成）**、**V1 商业增强版（100% 完成）**、**V2 多玩法与规模化（完成 4 / 6）**。
- **剩余可选 V2 扩展项**：
  1. 离线绿幕抠图与奢华虚拟背景替换（Chroma-Key Green Screen）
  2. 多机位局域网集中监控面板（Multi-Booth Fleet Monitor）
