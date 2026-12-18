# WebTools 平台部署与开发指南

WebTools 是一个专为 VPS（特别是 ARM64 / x86_64 架构）打造的轻量、美观、可热插拔的 Web 端多工具集成平台。

---

## 1. 快速本地运行 (Windows / Linux 开发调试)

### 环境要求

- Python 3.11+ (推荐 Anaconda 环境 `agy313`)
- 已安装依赖：`pip install -r requirements.txt`

### 启动服务

```powershell
# 在项目根目录下执行
python main.py

# 或者
D:\Anaconda3\envs\agy313\python.exe main.py
```

- 控制台大厅：[http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- 农场作物收益分析：[http://127.0.0.1:8000/tools/farm](http://127.0.0.1:8000/tools/farm)
- 网址批量管理器：[http://127.0.0.1:8000/tools/urls](http://127.0.0.1:8000/tools/urls)
- 电脑命令记录：[http://127.0.0.1:8000/tools/commands](http://127.0.0.1:8000/tools/commands)
- API 交互文档：[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

## 2. VPS (ARM64 / x86_64) Docker 一键部署

### 方案 A：使用一键部署脚本 (推荐)

将整个 `webtools` 项目目录上传至 VPS，赋予执行权限并运行：

```bash
chmod +x deploy_arm.sh
./deploy_arm.sh
```

### 方案 B：使用 Docker Compose 手动管理

```bash
# 1. 确保持久化目录存在
mkdir -p data/uploads

# 2. 构建并后台启动
docker compose up -d --build

# 3. 查看实时日志
docker compose logs -f

# 4. 停止或重启
docker compose restart
docker compose down
```

### 生产特性保障

1. **针对 ARM64 优化**：使用 `python:3.12-slim` 基础镜像并启用 `pip --prefer-binary`，优先使用 aarch64 预编译 wheel，避免在 1C1G 等小内存 ARM VPS 上编译 C 源码导致 OOM 或耗时过长。
2. **端口映射说明**：`docker-compose.yml` 默认将宿主机 **`60019`** 端口映射至容器 `8000` 端口，部署后通过 `http://<VPS公网IP>:60019/` 访问（如需修改端口请编辑 `docker-compose.yml` 中的 `ports`）。
3. **数据持久化与平滑升级**：挂载 `./data:/app/data`，SQLite 数据库 `webtools.db` 独立于容器生命周期；更新代码后执行 `docker compose up -d --build`，新插件表（如 `cmd_machines` / `cmd_entries`）会自动增量创建，已有数据零丢失。
4. **极低资源常驻**：内存限制上限 256MB，实测常驻仅约 35MB~50MB。

---

## 3. 开发者扩展指南：如何新增一个小工具？

WebTools 采用**自包含插件化微内核**，新增一个工具只需 3 步：

1. 在 `tools/` 目录下创建新文件夹，例如 `tools/my_tool/`；

2. 新建 `manifest.py` 声明工具元信息：
   
   ```python
   from core.plugin_manager import BaseManifest
   
   class Manifest(BaseManifest):
       id: str = "my_tool"
       name: str = "我的网络诊断小工具"
       category: str = "网络运维"
       icon: str = "activity"          # Lucide 图标名
       description: str = "一键探测 VPS 出网延迟与 DNS 解析速度"
       tags: list[str] = ["网络", "ping", "dns"]
       url_prefix: str = "/tools/my_tool"
   ```

3. （可选）新建 `models.py` 定义 `init_db()`，应用启动时会自动初始化插件专属 SQLite 表；

4. 新建 `router.py` 编写 FastAPI 路由逻辑：
   
   ```python
   from fastapi import APIRouter
   router = APIRouter()
   
   @router.get("/")
   async def tool_page():
       return {"status": "ok", "message": "My Tool is ready"}
   ```
   
   重启应用后，新工具会自动出现在：
- 顶部 `Ctrl + K` 全局快捷搜寻面板中；
- 侧边栏对应分类折叠项中；
- 首页工具大厅的响应式卡片流中。
