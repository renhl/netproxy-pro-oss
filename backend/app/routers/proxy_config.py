from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
import re
import asyncio
import logging
from app.services.proxy_service import proxy_service
from app.config import settings
from app.routers.system_proxy import get_system_proxy_state, set_system_proxy, unset_system_proxy
from app.utils.network import discover_local_ipv4, is_usable_lan_ipv4

router = APIRouter(prefix="/api/proxy", tags=["proxy"])
logger = logging.getLogger(__name__)

_VALID_HOST_RE = re.compile(
    r'^('
    r'((25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(25[0-5]|2[0-4]\d|[01]?\d\d?)'  # IPv4
    r'|localhost'
    r')$',
    re.IGNORECASE,
)

class ProxyConfig(BaseModel):
    host: str = Field(default="0.0.0.0", description="监听主机地址")
    port: int = Field(default=8889, ge=1, le=65535, description="端口范围 1-65535")

    @field_validator('host')
    @classmethod
    def validate_host(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError('host 不能为空')
        if not _VALID_HOST_RE.match(v):
            raise ValueError('host 必须是有效的 IPv4 地址或 localhost')
        if v.lower() == "localhost":
            return "localhost"
        return v

class ProxyStatus(BaseModel):
    is_running: bool
    host: str
    port: int
    requests_count: int


def reject_app_port_conflict(port: int) -> None:
    if port == settings.port:
        raise HTTPException(status_code=400, detail="代理端口不能和应用服务端口相同")


def _is_usable_local_ipv4(address: str) -> bool:
    return is_usable_lan_ipv4(address)


def _discover_local_ip() -> str:
    return discover_local_ipv4(default="127.0.0.1") or "127.0.0.1"


def _proxy_mobile_access_payload(local_ip: str) -> dict:
    raw_proxy_host = (settings.proxy_host or "0.0.0.0").strip()
    proxy_host = "localhost" if raw_proxy_host.lower() == "localhost" else raw_proxy_host
    local_proxy_address = f"127.0.0.1:{settings.proxy_port}"
    lan_accessible = False
    mobile_host = ""

    if proxy_host == "0.0.0.0":
        if _is_usable_local_ipv4(local_ip):
            lan_accessible = True
            mobile_host = local_ip
    elif _is_usable_local_ipv4(proxy_host):
        lan_accessible = True
        mobile_host = proxy_host

    mobile_proxy_address = f"{mobile_host}:{settings.proxy_port}" if lan_accessible else ""
    proxy_address = mobile_proxy_address or local_proxy_address
    warning = ""
    if not lan_accessible:
        if proxy_host in {"127.0.0.1", "localhost"}:
            warning = "当前代理仅监听本机，手机无法连接；请在系统设置里把监听主机改为 0.0.0.0。"
        else:
            warning = "暂未识别可给手机访问的局域网 IP，请确认电脑和手机在同一 Wi-Fi。"

    return {
        "local_ip": local_ip,
        "proxy_bind_host": proxy_host,
        "lan_accessible": lan_accessible,
        "proxy_address": proxy_address,
        "mobile_proxy_address": mobile_proxy_address,
        "local_proxy_address": local_proxy_address,
        "lan_warning": warning,
        "web_interface": f"http://{local_ip}:{settings.port}",
        "certificate_url": f"http://{local_ip}:{settings.port}/api/cert/mitm.it",
    }

@router.get("/config", response_model=ProxyConfig)
async def get_proxy_config():
    """获取代理配置"""
    return ProxyConfig(
        host=settings.proxy_host,
        port=settings.proxy_port
    )

@router.put("/config", response_model=ProxyConfig)
async def update_proxy_config(config: ProxyConfig):
    """更新并持久化代理配置；如果代理正在运行，自动切到新端口。"""
    try:
        reject_app_port_conflict(config.port)

        old_host = settings.proxy_host
        old_port = settings.proxy_port
        was_running = proxy_service.is_running
        system_proxy_was_current = False

        try:
            system_state = get_system_proxy_state(expected_port=old_port, expected_host=old_host)
            system_proxy_was_current = bool(system_state.get("isActive") and system_state.get("isCurrentApp"))
            if system_proxy_was_current:
                unset_system_proxy(expected_port=old_port, expected_host=old_host)
        except Exception as proxy_state_error:
            logger.warning(f"检查或关闭旧系统代理失败: {proxy_state_error}")

        if was_running:
            proxy_service.stop_proxy()
            await asyncio.sleep(0.3)
        
        settings.proxy_host = config.host
        settings.proxy_port = config.port
        settings.save_runtime_config()

        if was_running:
            try:
                proxy_service.start_proxy(config.host, config.port)
                if system_proxy_was_current and not set_system_proxy(config.host, config.port):
                    raise RuntimeError("系统代理端口重设失败")
            except Exception as start_error:
                settings.proxy_host = old_host
                settings.proxy_port = old_port
                settings.save_runtime_config()
                try:
                    proxy_service.start_proxy(old_host, old_port)
                except Exception:
                    pass
                if system_proxy_was_current:
                    set_system_proxy(old_host, old_port)
                raise HTTPException(
                    status_code=409,
                    detail=f"端口 {config.port} 启动失败，已恢复原配置: {start_error}",
                )
        elif system_proxy_was_current and not set_system_proxy(config.host, config.port):
            settings.proxy_host = old_host
            settings.proxy_port = old_port
            settings.save_runtime_config()
            set_system_proxy(old_host, old_port)
            raise HTTPException(status_code=409, detail="系统代理端口重设失败，已恢复原配置")
        
        return ProxyConfig(
            host=config.host,
            port=config.port
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新代理配置失败: {str(e)}")

@router.get("/status", response_model=ProxyStatus)
async def get_proxy_status():
    """获取代理状态"""
    return ProxyStatus(
        is_running=proxy_service.is_running,
        host=(proxy_service.listen_host or settings.proxy_host) if proxy_service.is_running else settings.proxy_host,
        port=(proxy_service.listen_port or settings.proxy_port) if proxy_service.is_running else settings.proxy_port,
        requests_count=len(proxy_service.requests)
    )

@router.post("/start")
async def start_proxy(config: ProxyConfig = None):
    """启动代理服务"""
    try:
        if config:
            host = config.host
            port = config.port
        else:
            host = settings.proxy_host
            port = settings.proxy_port

        reject_app_port_conflict(port)
        
        proxy_service.start_proxy(host, port)
        
        return {
            "success": True,
            "message": "代理服务启动成功",
            "host": host,
            "port": port
        }
    except HTTPException:
        raise
    except Exception as e:
        message = str(e)
        status_code = 409 if "Address already in use" in message or "address already in use" in message else 500
        detail = message if message.startswith("代理启动失败") else f"代理启动失败: {message}"
        raise HTTPException(status_code=status_code, detail=detail)

@router.post("/stop")
async def stop_proxy():
    """停止代理服务"""
    try:
        proxy_service.stop_proxy()
        return {
            "success": True,
            "message": "代理服务停止成功"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"停止代理失败: {str(e)}")

@router.post("/restart")
async def restart_proxy(config: ProxyConfig = None):
    """重启代理服务"""
    try:
        # Validate before stopping a healthy service. Invalid restart requests
        # must not interrupt devices already connected to the proxy.
        host = config.host if config else settings.proxy_host
        port = config.port if config else settings.proxy_port
        reject_app_port_conflict(port)
        proxy_service.stop_proxy()
        await asyncio.sleep(1)
        proxy_service.start_proxy(host, port)
        
        return {
            "success": True,
            "message": "代理服务重启成功",
            "host": host,
            "port": port
        }
    except HTTPException:
        raise
    except Exception as e:
        message = str(e)
        status_code = 409 if "Address already in use" in message or "address already in use" in message else 500
        detail = message if message.startswith("代理重启失败") else f"代理重启失败: {message}"
        raise HTTPException(status_code=status_code, detail=detail)

@router.get("/local-ip")
async def get_local_ip():
    """获取本机局域网 IP 地址，用于移动端连接"""
    try:
        local_ip = _discover_local_ip()
        
        return {
            "success": True,
            "data": _proxy_mobile_access_payload(local_ip)
        }
    except Exception as e:
        local_ip = "127.0.0.1"
        return {
            "success": False,
            "message": f"获取本机IP失败: {str(e)}",
            "data": _proxy_mobile_access_payload(local_ip)
        }
