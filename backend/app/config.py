import os
import sys
import json
import logging
import ipaddress
from pathlib import Path
from typing import Any
from pydantic_settings import BaseSettings


logger = logging.getLogger(__name__)

RUNTIME_CONFIG_SCHEMA_VERSION = 3
SAFE_DEFAULT_PROXY_HOST = "127.0.0.1"
LEGACY_WILDCARD_PROXY_HOST = "0.0.0.0"


def _get_app_data_dir() -> Path:
    """获取跨平台的应用数据目录"""
    override = os.environ.get("APP_DATA_DIR")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "NetProxy Pro OSS"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home())) / "NetProxy Pro OSS"
    else:
        base = Path.home() / ".netproxy-pro-oss"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _is_valid_runtime_proxy_host(host: str) -> bool:
    normalized = str(host or "").strip().lower()
    if normalized == "localhost":
        return True
    try:
        return ipaddress.ip_address(normalized).version == 4
    except ValueError:
        return False


class Settings(BaseSettings):
    """
    NetProxy Pro 应用配置类
    支持从环境变量和 .env 文件读取配置
    """

    # 数据库配置（安装包默认使用 SQLite；如需 MySQL 可在 .env 中覆盖）
    database_host: str = "localhost"
    database_port: int = 3306
    database_name: str = "netproxy"
    database_user: str = "root"
    database_password: str = ""
    database_type: str = "sqlite"

    # 应用配置
    app_name: str = "NetProxy Pro"
    app_version: str = "1.0.0"
    debug: bool = False
    log_level: str = "INFO"

    # 服务器配置
    host: str = "127.0.0.1"
    port: int = 8090

    # 代理配置
    proxy_host: str = "127.0.0.1"
    proxy_port: int = 8889
    proxy_max_requests: int = 5000  # 内存中保留的最大请求数，超过后自动清理旧请求
    proxy_max_body_capture_size: int = 256 * 1024  # 单个请求/响应正文最多捕获 256KB，避免大文件拖垮 UI
    proxy_live_body_preview_size: int = 64 * 1024  # WebSocket/实时列表正文预览上限
    proxy_image_preview_max_size: int = 256 * 1024  # 单张图片响应预览上限，避免大图拖垮 UI
    proxy_image_preview_cache_items: int = 128  # 图片预览独立缓存条数
    proxy_image_preview_cache_size: int = 16 * 1024 * 1024  # 图片预览独立缓存总大小
    proxy_live_request_limit: int = 500  # WebSocket/实时列表默认返回最近请求数
    proxy_live_request_limit_max: int = 1000  # WebSocket/实时列表服务端硬上限

    # WebSocket 配置
    websocket_port: int = 8091
    websocket_heartbeat_interval: int = 30

    # 证书配置
    cert_dir: str = "./certificates"
    cert_auto_generate: bool = True

    # 文件上传配置
    max_upload_size: int = 10 * 1024 * 1024
    allowed_file_types: list = [".json", ".txt", ".xml", ".csv"]

    # 缓存配置
    cache_ttl: int = 300
    max_cache_size: int = 1000

    # 用户运行时配置文件（首次启动自动创建，供设置页持久化修改）
    runtime_config_file: str = "runtime_config.json"

    @property
    def actual_cert_dir(self) -> str:
        """获取实际的证书目录路径（存储在用户数据目录中）"""
        cert_path = _get_app_data_dir() / "certificates"
        cert_path.mkdir(parents=True, exist_ok=True)
        return str(cert_path)

    @property
    def database_url(self) -> str:
        """根据数据库类型返回数据库连接 URL"""
        if self.database_type.lower() == "mysql":
            return (
                f"mysql+pymysql://{self.database_user}:{self.database_password}"
                f"@{self.database_host}:{self.database_port}/{self.database_name}"
            )
        # SQLite：数据库存储在跨平台应用数据目录
        db_path = _get_app_data_dir() / "netproxy.db"
        return f"sqlite:///{db_path}"

    @property
    def is_production(self) -> bool:
        return not self.debug

    @property
    def runtime_config_path(self) -> Path:
        return _get_app_data_dir() / self.runtime_config_file

    def _runtime_config_payload(self) -> dict[str, Any]:
        return {
            "schema_version": RUNTIME_CONFIG_SCHEMA_VERSION,
            "proxy": {
                "host": self.proxy_host,
                "port": self.proxy_port,
            }
        }

    def _try_save_runtime_config(self, action: str) -> bool:
        try:
            self.save_runtime_config()
            return True
        except Exception as exc:
            logger.warning(f"{action}: {exc}")
            return False

    def ensure_runtime_config(self) -> None:
        """
        加载并规范化用户运行时配置。
        首次启动时用当前默认值创建配置文件，之后设置页修改会持久化到这里。
        """
        path = self.runtime_config_path
        if not path.exists():
            if self._try_save_runtime_config("Runtime config initialization skipped"):
                logger.info(f"Runtime config initialized: {path}")
            return

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            proxy_config = payload.get("proxy", {}) if isinstance(payload, dict) else {}

            schema_version = int(payload.get("schema_version", 0)) if isinstance(payload, dict) else 0
            host = str(proxy_config.get("host", self.proxy_host)).strip()
            if host.lower() == "localhost":
                host = "localhost"
            port = int(proxy_config.get("port", self.proxy_port))
            if schema_version < 2 and host == LEGACY_WILDCARD_PROXY_HOST:
                logger.info("Runtime config keeps legacy proxy host 0.0.0.0 for mobile capture")
                host = LEGACY_WILDCARD_PROXY_HOST
            if schema_version < RUNTIME_CONFIG_SCHEMA_VERSION and host in {"127.0.0.1", "localhost"}:
                logger.info("Kept local proxy binding")
                host = SAFE_DEFAULT_PROXY_HOST
            if not _is_valid_runtime_proxy_host(host):
                raise ValueError("proxy.host must be an IPv4 address or localhost")
            if port < 1 or port > 65535:
                raise ValueError("proxy.port out of range")

            self.proxy_host = host
            self.proxy_port = port
            self._try_save_runtime_config("Runtime config normalization skipped")
            logger.info(f"Runtime config loaded: {path}")
        except Exception as exc:
            logger.warning(f"Runtime config invalid, reset to defaults: {exc}")
            self._try_save_runtime_config("Runtime config reset save skipped")

    def save_runtime_config(self) -> None:
        path = self.runtime_config_path
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(self._runtime_config_payload(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(path)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # 忽略 .env 中存在但 Settings 里不再声明的旧字段，保证兼容性


# 全局配置实例
settings = Settings()
settings.ensure_runtime_config()
