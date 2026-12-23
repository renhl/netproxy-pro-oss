from fastapi import FastAPI, Request, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
import uvicorn
from app.config import settings, _get_app_data_dir
from app.services.proxy_service import set_main_event_loop
import os
from pathlib import Path
from typing import Optional
from app.models.database import engine, Base
from app.models.domain_whitelist import DomainWhitelist, ProxyFilterConfig
from app.models.ai_provider import AIProviderConfig, ensure_ai_provider_schema
from app.routers import ai_access, ai_extensions
from app.services.codex_setup_service import codex_setup_service
from app.models.ai_test_case import AITestCase
from app.models.request import ensure_request_schema
from app.models.user import ensure_user_session_schema
from app.routers import websocket, requests, mock, proxy_config, certificates, user_proxy, scenarios, system_proxy, region_config, delay_config, domain_whitelist, capture_control, environments, ai, auth, projects
from app.services.proxy_service import proxy_service
from app.services.websocket_manager import websocket_manager
import asyncio
import logging
from logging.handlers import RotatingFileHandler


def _build_logging_handlers() -> list[logging.Handler]:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        log_file = str(_get_app_data_dir() / "netproxy.log")
        handlers.insert(
            0,
            RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding='utf-8'),
        )
    except Exception as exc:
        print(f"NetProxy log file disabled: {exc}")
    return handlers


# 配置日志（写入用户数据目录，避免写入可能只读的 app bundle）
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=_build_logging_handlers()
)
for noisy_logger in ("mitmproxy", "mitmproxy.proxy.server", "mitmproxy.proxy.mode_servers"):
    logging.getLogger(noisy_logger).setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def _localize_validation_message(error: dict) -> str:
    """把 Pydantic 常见英文校验文案收敛成中文，避免直接透到前端。"""
    error_type = str(error.get("type") or "")
    message = str(error.get("msg") or "")
    ctx = error.get("ctx") if isinstance(error.get("ctx"), dict) else {}

    if error_type == "missing":
        return "缺少必填字段"
    if error_type in {"less_than_equal", "less_than"}:
        limit_key = "le" if error_type == "less_than_equal" else "lt"
        op_text = "小于或等于" if error_type == "less_than_equal" else "小于"
        return f"输入值必须{op_text} {ctx.get(limit_key)}"
    if error_type in {"greater_than_equal", "greater_than"}:
        limit_key = "ge" if error_type == "greater_than_equal" else "gt"
        op_text = "大于或等于" if error_type == "greater_than_equal" else "大于"
        return f"输入值必须{op_text} {ctx.get(limit_key)}"
    if error_type.startswith("value_error") and message.startswith("Value error, "):
        return message.replace("Value error, ", "", 1)
    if message == "Input should be a valid integer":
        return "请输入有效整数"
    if message == "Input should be a valid string":
        return "请输入有效字符串"
    if message == "Field required":
        return "缺少必填字段"
    return message or "请求参数校验失败"

# 创建FastAPI应用
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="基于 mitmproxy 的智能网络代理测试平台",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_cache_frontend_middleware(request: Request, call_next):
    """本地桌面应用前端禁止持久缓存，避免 WKWebView 包更新后继续运行旧 JS。"""
    response = await call_next(request)
    path = request.url.path
    content_type = response.headers.get("content-type", "")
    if path == "/" or path.startswith("/assets/") or content_type.startswith("text/html"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


# 应用启动事件
@app.on_event("startup")
async def startup_event():
    """
    应用启动事件处理
    初始化数据库、启动代理服务、启动WebSocket心跳
    """
    try:
        logger.info(f"Starting {settings.app_name} v{settings.app_version}")

        # 将当前 uvicorn 事件循环注入 proxy_service，确保跨线程 WebSocket 广播正常
        set_main_event_loop(asyncio.get_event_loop())

        # 创建数据库表
        try:
            Base.metadata.create_all(bind=engine)
            ensure_ai_provider_schema(engine)
            ensure_request_schema(engine)
            ensure_user_session_schema(engine)
            logger.info("Database tables created successfully")
        except Exception as db_error:
            logger.error(f"Database creation failed: {db_error}")
            # 继续运行，即使数据库创建失败
            logger.warning("Continuing without database initialization")
        
        # 启动代理服务。端口被占用时仍允许应用进入设置页，用户可以改成可用端口。
        try:
            proxy_service.start_proxy(settings.proxy_host, settings.proxy_port)
            logger.info(f"Proxy service started on {settings.proxy_host}:{settings.proxy_port}")
        except Exception as proxy_error:
            logger.warning(
                "Proxy service did not start on %s:%s: %s",
                settings.proxy_host,
                settings.proxy_port,
                proxy_error,
            )
        
        # 启动WebSocket心跳任务
        asyncio.create_task(websocket_heartbeat())
        logger.info("WebSocket heartbeat task started")
        
        logger.info("Application startup completed successfully")
        
        # 创建就绪标记文件，通知 Swift 启动器前端可以加载了。
        # 只写用户数据目录，避免修改可能只读或签名保护的 app bundle。
        app_data_dir = os.getenv('APP_DATA_DIR', str(_get_app_data_dir()))
        ready_locations = [Path(app_data_dir) / ".backend_ready"]
        for ready_marker in ready_locations:
            try:
                ready_marker.parent.mkdir(parents=True, exist_ok=True)
                ready_marker.touch()
                logger.info(f"✅ Ready marker created: {ready_marker}")
            except Exception as marker_error:
                logger.warning(f"Failed to create ready marker at {ready_marker}: {marker_error}")
        
    except Exception as e:
        logger.error(f"Error during startup: {e}")
        raise

# 应用关闭事件
@app.on_event("shutdown")
async def shutdown_event():
    """
    应用关闭事件处理
    停止代理服务、清理资源
    """
    try:
        logger.info("Application shutdown started")
        await codex_setup_service.shutdown()
        
        # 删除用户数据目录中的就绪标记文件
        app_data_dir = os.getenv('APP_DATA_DIR', str(_get_app_data_dir()))
        for marker in [Path(app_data_dir) / ".backend_ready"]:
            try:
                if marker.exists():
                    marker.unlink()
                    logger.info(f"Ready marker removed: {marker}")
            except Exception as marker_error:
                logger.warning(f"Failed to remove ready marker {marker}: {marker_error}")
        
        # 停止代理服务
        proxy_service.stop_proxy()
        logger.info("Proxy service stopped")
        
        # 清理WebSocket连接
        await websocket_manager.broadcast({
            "type": "system_message",
            "message": "服务器正在关闭",
            "level": "warning"
        })
        
        logger.info("Application shutdown completed")
        
    except Exception as e:
        logger.error(f"Error during shutdown: {e}")

# 注册路由
app.include_router(user_proxy.router)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(websocket.router)
app.include_router(requests.router)
app.include_router(mock.router)
app.include_router(proxy_config.router)
app.include_router(certificates.router)
app.include_router(scenarios.router)  # 场景测试路由
app.include_router(system_proxy.router)  # 系统代理管理路由
app.include_router(region_config.router)  # 地区配置管理路由
app.include_router(delay_config.router)  # 网络延迟配置路由
app.include_router(domain_whitelist.router)  # 域名白名单管理路由
app.include_router(capture_control.router)  # 抓包控制路由
app.include_router(environments.router)  # 环境配置管理路由
app.include_router(ai.router)
app.include_router(ai_extensions.router)
app.include_router(ai_access.router)  # AI Provider 与抓包分析路由

# 添加 mitm.it 直接路由
@app.get("/mitm.it", response_class=HTMLResponse)
async def mitm_it_direct(request: Request):
    """mitm.it 直接访问"""
    from app.routers.certificates import mitm_it_page
    return await mitm_it_page(request)

@app.get("/health")
async def health_check():
    """健康检查接口"""
    return {
        "status": "healthy",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "proxy_running": proxy_service.is_running,
        "websocket_connections": websocket_manager.get_connection_count()
    }


def _as_frontend_dir(path: Path) -> Optional[Path]:
    """如果路径可作为前端 dist 目录，返回目录路径。"""
    candidate = path.parent if path.is_file() and path.name == "index.html" else path
    if (candidate / "package.json").is_file():
        return None
    if (candidate / "index.html").is_file():
        return candidate
    return None


def _resolve_frontend_path() -> Optional[Path]:
    """按打包环境、显式环境变量、开发环境的顺序查找前端 dist。"""
    cwd = Path.cwd().resolve()
    backend_dir = Path(__file__).resolve().parents[1]
    project_or_resources_dir = backend_dir.parent
    env_frontend = os.getenv("FRONTEND_DIST")

    candidates = []
    if env_frontend:
        candidates.append(Path(env_frontend).expanduser())

    candidates.extend([
        cwd.parent / "index.html",                 # packaged: Resources/backend -> Resources/index.html
        cwd / "index.html",                        # packaged variants
        cwd.parent / "frontend" / "dist",          # development when cwd is backend/
        cwd.parent / "frontend",                   # Electron packaged: resources/frontend/index.html
        project_or_resources_dir / "index.html",   # packaged: Resources/index.html
        project_or_resources_dir / "frontend" / "dist",  # development
        project_or_resources_dir / "frontend",     # Electron packaged: resources/frontend/index.html
    ])

    seen = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        frontend_dir = _as_frontend_dir(resolved)
        logger.info(f"Checking frontend candidate: {resolved} -> {bool(frontend_dir)}")
        if frontend_dir:
            return frontend_dir

    return None


def _is_backend_path(path: str) -> bool:
    """避免 SPA 兜底路由吞掉 API、文档和系统探活路径。"""
    return (
        path.startswith("api/")
        or path.startswith("ws/")
        or path in {"docs", "redoc", "openapi.json", "health", "mitm.it"}
    )


def create_fallback_root_handler() -> None:
    """创建备用的根路径处理器"""
    @app.get("/", response_class=HTMLResponse)
    async def root():
        """根路径，返回简单的状态页面"""
        proxy_status = "运行中" if proxy_service.is_running else "已停止"
        ws_count = websocket_manager.get_connection_count()
        
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>NetProxy Pro</title>
            <meta charset="utf-8">
        </head>
        <body>
            <h1>🚀 NetProxy Pro</h1>
            <p>基于 mitmproxy 的网络代理测试平台</p>
            <p><strong>后端API:</strong> 运行中</p>
            <p><strong>代理服务:</strong> {proxy_status}</p>
            <p><strong>WebSocket连接:</strong> {ws_count} 个</p>
            <p><a href="/docs">API文档</a></p>
        </body>
        </html>
        """


def _frontend_unavailable_response(frontend_path: Path) -> HTMLResponse:
    """前端构建产物暂不可用时返回稳定页面，避免 FileResponse 抛 500。"""
    return HTMLResponse(
        content=f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>NetProxy Pro</title>
            <meta charset="utf-8">
        </head>
        <body>
            <h1>NetProxy Pro</h1>
            <p>前端页面正在构建或暂不可用，请稍后刷新。</p>
            <p><strong>后端 API:</strong> 运行中</p>
            <p><strong>前端目录:</strong> {frontend_path}</p>
            <p><a href="/health">健康检查</a> · <a href="/docs">API 文档</a></p>
        </body>
        </html>
        """,
        status_code=503,
    )


def mount_frontend() -> None:
    """挂载 Vue 构建产物；找不到 dist 时保留后端状态页。"""
    frontend_path = _resolve_frontend_path()
    if not frontend_path:
        logger.warning("Frontend dist not found; using backend fallback page")
        create_fallback_root_handler()
        return

    logger.info(f"Using frontend dist: {frontend_path}")
    try:
        assets_path = frontend_path / "assets"
        if assets_path.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_path)), name="assets")

        index_path = frontend_path / "index.html"

        @app.get("/")
        async def serve_frontend_root():
            """服务前端应用 - 根路径"""
            if not index_path.is_file():
                return _frontend_unavailable_response(frontend_path)
            return FileResponse(index_path)

        @app.get("/{full_path:path}")
        async def serve_frontend_spa(full_path: str):
            """服务前端 SPA 路由，同时让后端路径正常返回 404。"""
            if _is_backend_path(full_path) or full_path.startswith("assets/"):
                raise HTTPException(status_code=404, detail="接口不存在")
            if not index_path.is_file():
                return _frontend_unavailable_response(frontend_path)
            return FileResponse(index_path)

    except Exception as e:
        logger.error(f"挂载前端静态文件失败: {e}", exc_info=True)
        create_fallback_root_handler()


mount_frontend()

# WebSocket心跳任务
async def websocket_heartbeat():
    """
    WebSocket心跳任务
    定期向所有连接的客户端发送心跳包，保持连接活跃
    """
    while True:
        try:
            await asyncio.sleep(settings.websocket_heartbeat_interval)
            await websocket_manager.ping_all()
            logger.debug(f"WebSocket heartbeat sent to {websocket_manager.get_connection_count()} connections")
        except Exception as e:
            logger.error(f"Error in websocket heartbeat: {e}")
            # 心跳失败时等待更长时间再重试
            await asyncio.sleep(60)

# 全局异常处理
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """处理 HTTP 异常（404、500 等）"""
    logger.warning(f"HTTP {exc.status_code}: {exc.detail} - {request.url.path}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": f"HTTP {exc.status_code}",
            "detail": exc.detail
        },
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """处理请求验证错误"""
    errors = []
    for error in exc.errors():
        normalized_error = dict(error)
        ctx = normalized_error.get("ctx")
        if isinstance(ctx, dict):
            normalized_error["ctx"] = {
                key: str(value) if isinstance(value, Exception) else value
                for key, value in ctx.items()
            }
        normalized_error["msg"] = _localize_validation_message(normalized_error)
        errors.append(normalized_error)

    logger.warning(f"Validation error: {errors} - {request.url.path}")
    return JSONResponse(
        status_code=422,
        content={
            "error": "请求验证失败",
            "detail": jsonable_encoder(errors)
        },
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理（仅处理未捕获的异常）"""
    logger.error(f"Global exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "服务端内部错误",
            "detail": str(exc) if settings.debug else "服务端发生异常，请稍后重试"
        },
    )

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
        access_log=settings.debug
    )
