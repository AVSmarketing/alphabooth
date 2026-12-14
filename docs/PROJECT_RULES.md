# AlphaBooth 项目工程规范与红线

本文件为所有开发与运维贡献者必须遵守的工程红线，旨在确保 AlphaBooth 在婚礼及商业活动现场 **零中断、低内存、可回滚、易维护**。

---

## 1. 离线优先红线（Offline-First Red Lines）

1. **禁止任何外部 CDN 依赖**：
   - 前端构建产物不得引用任何外网 CSS、JS、Google Fonts、图标库或在线二维码 API。
   - 所有图标、二维码生成库（如 `qrcode`）、样式必须打包进本地静态资源。
2. **局域网闭环**：
   - 所有拍摄、合成、打印、WebSocket 推送、iPad 选片、手机扫码下载（`/download/{session_id}`）必须在完全断网（仅局域网路由器）状态下 100% 正常工作。
3. **外网能力必须队列化**：
   - 邮件（Email）与 WhatsApp 分享在现场一律先写入 SQLite `share_queue`（状态 `pending`），不得阻塞用户操作或因无网报错。

---

## 2. 硬件资源约束规范（i5 / 8GB RAM / 256GB SSD）

### 内存控制（8GB RAM 红线）
1. **单图流式处理**：Pillow 合成 300 DPI（约 1800×1200 或 1200×1800）图像时，必须使用 `with Image.open(...) as img:` 及时释放句柄；禁止在内存中长期缓存原图字节数组。
2. **禁止向 iPad 下发原图做列表渲染**：
   - `/share` 相册墙必须仅加载 600px 宽轻量缩略图（`/api/sessions/{id}/thumb`），仅在用户点击下载原图或打印时读取 300 DPI 成片。
3. **MJPEG 实时取景限帧**：
   - 实时取景分辨率控制在 720p 以内、帧率 12~15 FPS，避免占用过多 CPU 与局域网带宽。
4. **单线程/串行打印 Worker**：
   - 打印队列采用单消费者后台 Worker 串行下发，避免同时向 Windows Spooler 塞入大量高分辨率位图导致内存飙升。

### 磁盘安全与预警（256GB SSD 红线）
1. **20GB 可用空间预警**：
   - `/api/health` 必须实时检测 `data/` 所在磁盘分区的可用空间；当 `disk_free_gb < 20.0` 时，`low_disk_warning` 置为 `true`，并在 `/admin` 顶部高亮告警。
2. **原子落盘（Atomic Write）**：
   - 所有相机原图、300 DPI 成片、600px 缩略图必须先写入同目录 `.tmp` 临时文件并 `flush`，再调用 `os.replace(tmp_path, final_path)`，防止意外断电或拔线产生损坏文件。
3. **SQLite WAL 模式**：
   - 必须启用 `PRAGMA journal_mode=WAL;` 与 `PRAGMA busy_timeout=5000;`，保证高频并发读写（拍摄 + 打印 Worker + iPad 查询）不锁库、不损坏。

---

## 3. 硬件抽象与 Mock-First 规范

1. **严格面向接口编程**：
   - 业务逻辑层（API / Services）只能依赖 `CameraProvider` 和 `PrinterProvider` 抽象基类，禁止在路由或服务中直接 `import` Windows 专有库（如 `win32print`、Sony CrSDK DLL）。
2. **Mock 实现必须完整可运行**：
   - `MockCameraProvider` 必须提供真实可用的 MJPEG 实时取景帧与可落盘的高清 JPEG 样张。
   - `MockPrinterProvider` 必须模拟真实打印耗时、支持模拟余纸递减及故障注入，确保无需实机即可通过全部 `pytest` 测试与前端联调。
3. **专有二进制不入库**：
   - Sony CrSDK 与 DNP CyStat64 的 DLL / 头文件 / 安装包严禁提交至 Git 仓库，统一通过 `.gitignore` 忽略，并在 `hardware/README.md` 记录放置路径。

---

## 4. 代码质量与验证规范

- **后端**：Python 3.12+，类型标注清晰，关键路径（会话创建、连拍合成、打印队列、离线分享、健康检查）必须有 `pytest` 端到端测试覆盖。
- **前端**：React + TypeScript 开启 `strict: true`，禁止未处理的 `any`；每次提交前必须确保 `npm run build`（含 `tsc -b && vite build`）零错误通过。
- **安全与防误触**：`/admin` 入口在 `/booth` 中默认隐藏（左上角 5 连击 + PIN 校验），防止现场宾客误操作。

---

## 5. Git 提交规范

采用精简版 **Conventional Commits**，提交信息清晰描述改动意图：

- `docs: ...` — 文档初始化与更新（如 `README.md`、`docs/`、`hardware/README.md`）
- `feat: ...` — 新功能或模块搭建（如 `feat(backend): ...`、`feat(frontend): ...`）
- `fix: ...` — 缺陷修复
- `refactor: ...` — 代码重构（不改变外部行为）
- `test: ...` — 测试用例补充或修复
- `chore: ...` — 构建脚本、依赖或忽略配置调整

推送前必须先在本地运行测试与构建验证，确保 `main` 分支随时可部署。
