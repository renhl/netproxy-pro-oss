"""
系统代理管理路由
"""
import platform
import subprocess
import logging
import re
import json
import ipaddress
from typing import Dict, Any, Optional
from urllib.parse import urlparse
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from app.config import settings, _get_app_data_dir

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/system-proxy", tags=["system-proxy"])

class ProxyConfig(BaseModel):
    host: str
    port: int = Field(..., ge=1, le=65535)

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        host = str(value or "").strip()
        if not host:
            raise ValueError("host 不能为空")
        if host.lower() == "localhost":
            return host
        try:
            if ipaddress.ip_address(host).version == 4:
                return host
        except ValueError:
            pass
        raise ValueError("host 必须是有效的 IPv4 地址或 localhost")

class SystemProxyResponse(BaseModel):
    success: bool
    message: str
    data: Dict[str, Any] = Field(default_factory=dict)

@router.get("/status")
async def get_system_proxy_status(expected_port: int = None, expected_host: Optional[str] = None):
    """获取系统代理状态
    
    Args:
        expected_port: 期望的代理端口，用于验证系统代理是否指向当前应用
    """
    try:
        return {
            "success": True,
            "data": get_system_proxy_state(expected_port, expected_host)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取系统代理状态失败: {str(e)}")

@router.post("/start")
async def start_system_proxy(config: ProxyConfig):
    """启动系统代理"""
    try:
        success = set_system_proxy(config.host, config.port)
        
        if success:
            return {
                "success": True,
                "message": "系统代理启动成功",
                "data": {
                    "host": config.host,
                    "port": config.port
                }
            }
        else:
            return {
                "success": False,
                "message": "系统代理启动失败，请检查权限"
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"启动系统代理失败: {str(e)}")

@router.post("/stop")
async def stop_system_proxy():
    """停止系统代理"""
    try:
        success = unset_system_proxy(expected_port=settings.proxy_port, expected_host=settings.proxy_host)
        
        if success:
            return {
                "success": True,
                "message": "系统代理已停止"
            }
        else:
            return {
                "success": False,
                "message": "停止系统代理失败，请检查权限"
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"停止系统代理失败: {str(e)}")

def get_system_proxy_state(expected_port: Optional[int] = None, expected_host: Optional[str] = None) -> Dict[str, Any]:
    """读取系统代理状态，供 API 和代理端口切换流程共用。"""
    system = platform.system()
    is_active = False
    current_proxy = None
    network_service = None

    if system == "Darwin":
        is_active, current_proxy, network_service = _get_macos_proxy_status()
    elif system == "Windows":
        is_active, current_proxy = _get_windows_proxy_status()
    elif system == "Linux":
        is_active, current_proxy = _get_linux_proxy_status()

    is_current_app = bool(
        is_active
        and current_proxy
        and expected_port
        and _verify_proxy_target(current_proxy, expected_port, expected_host)
    )
    return {
        "isActive": is_active,
        "currentProxy": current_proxy,
        "isCurrentApp": is_current_app,
        "expectedHost": expected_host,
        "expectedPort": expected_port,
        "system": system,
        "networkService": network_service,
    }

def set_system_proxy(host: str, port: int) -> bool:
    """设置系统代理。"""
    system = platform.system()
    _save_system_proxy_backup(host, port)
    if system == "Darwin":
        return _set_macos_proxy(host, port)
    if system == "Windows":
        return _set_windows_proxy(host, port)
    if system == "Linux":
        return _set_linux_proxy(host, port)
    return False

def unset_system_proxy(expected_port: Optional[int] = None, expected_host: Optional[str] = None) -> bool:
    """关闭本应用设置的系统代理；expected_port 为空时关闭所有当前代理。"""
    restored = _restore_system_proxy_backup(expected_port, expected_host)
    if restored is not None:
        return restored

    system = platform.system()
    if system == "Darwin":
        return _unset_macos_proxy(expected_port=expected_port, expected_host=expected_host)
    if system == "Windows":
        return _unset_windows_proxy(expected_port=expected_port, expected_host=expected_host)
    if system == "Linux":
        return _unset_linux_proxy(expected_port=expected_port, expected_host=expected_host)
    return False

def _normalize_proxy_host(host: Optional[str]) -> Optional[str]:
    if host is None:
        return None
    normalized = host.strip().strip("[]").lower()
    if not normalized:
        return None
    if normalized in {"0.0.0.0", "::", "localhost", "127.0.0.1", "::1"}:
        return "127.0.0.1"
    return normalized


def _extract_proxy_targets(current_proxy: str) -> list[tuple[Optional[str], int]]:
    """解析 macOS、Windows、Linux 常见代理字符串为 host/port 列表。"""
    targets: list[tuple[Optional[str], int]] = []
    for raw_part in re.split(r"[;\s]+", current_proxy or ""):
        part = raw_part.strip()
        if not part:
            continue
        if "=" in part:
            part = part.split("=", 1)[1].strip()
        if not part:
            continue

        parsed_text = part if "://" in part else f"//{part}"
        try:
            parsed = urlparse(parsed_text)
            if parsed.port:
                targets.append((_normalize_proxy_host(parsed.hostname), int(parsed.port)))
                continue
        except ValueError:
            pass

        for port_text in re.findall(r":(\d+)", part):
            targets.append((None, int(port_text)))
    return targets


def _verify_proxy_target(current_proxy: str, expected_port: int, expected_host: Optional[str] = None) -> bool:
    """验证代理是否匹配当前应用。expected_host 为空时保持旧的仅端口兼容判断。"""
    try:
        expected_host = _normalize_proxy_host(expected_host)
        targets = _extract_proxy_targets(current_proxy)
        if not targets:
            return False

        if expected_host is None:
            return any(port == expected_port for _, port in targets)

        return all(host == expected_host and port == expected_port for host, port in targets)
    except Exception:
        return False


def _verify_proxy_port(current_proxy: str, expected_port: int) -> bool:
    """向后兼容旧调用：只验证端口。新代码优先使用 _verify_proxy_target。"""
    return _verify_proxy_target(current_proxy, expected_port)


def _should_unset_proxy(proxy: Optional[str], expected_port: Optional[int], expected_host: Optional[str]) -> bool:
    if expected_port is None:
        return True
    return _verify_proxy_target(proxy or "", expected_port, expected_host)

def _run_networksetup(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["networksetup", *args],
        capture_output=True,
        text=True,
        check=True,
    )


def _system_proxy_backup_path():
    return _get_app_data_dir() / "system_proxy_backup.json"


def _write_system_proxy_backup(payload: dict[str, Any]) -> None:
    path = _system_proxy_backup_path()
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _read_system_proxy_backup() -> Optional[dict[str, Any]]:
    path = _system_proxy_backup_path()
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else None
    except Exception as exc:
        logger.warning(f"读取系统代理备份失败: {exc}")
        return None


def _clear_system_proxy_backup() -> None:
    try:
        _system_proxy_backup_path().unlink()
    except FileNotFoundError:
        pass
    except Exception as exc:
        logger.warning(f"清理系统代理备份失败: {exc}")


def _backup_app_proxy_matches(
    payload: Optional[dict[str, Any]],
    expected_host: Optional[str],
    expected_port: Optional[int],
) -> bool:
    if expected_port is None or not isinstance(payload, dict):
        return False

    app_proxy = payload.get("app_proxy")
    if not isinstance(app_proxy, dict):
        return False

    try:
        backup_port = int(app_proxy.get("port"))
    except (TypeError, ValueError):
        return False

    if backup_port != expected_port:
        return False

    if expected_host is None:
        return True

    return app_proxy.get("host") == _normalize_proxy_host(expected_host)


def _proxy_to_host_port(proxy: Optional[str]) -> Optional[tuple[str, int]]:
    targets = _extract_proxy_targets(proxy or "")
    for host, port in targets:
        if host:
            return host, port
    return None


def _capture_system_proxy_state(system: str) -> dict[str, Any]:
    if system == "Darwin":
        services = _get_macos_target_services() or _get_macos_network_services()
        if not services:
            return {}
        return {
            "services": [
                {
                    "service": service,
                    "web": dict(zip(("active", "proxy"), _get_macos_service_proxy(service, secure=False))),
                    "secure": dict(zip(("active", "proxy"), _get_macos_service_proxy(service, secure=True))),
                }
                for service in services
            ]
        }

    if system == "Windows":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            ) as key:
                try:
                    enabled = bool(winreg.QueryValueEx(key, "ProxyEnable")[0])
                except FileNotFoundError:
                    enabled = False
                try:
                    server = winreg.QueryValueEx(key, "ProxyServer")[0]
                except FileNotFoundError:
                    server = ""
                try:
                    override = winreg.QueryValueEx(key, "ProxyOverride")[0]
                except FileNotFoundError:
                    override = None
                return {"enabled": enabled, "server": server, "override": override}
        except Exception as exc:
            logger.warning(f"捕获 Windows 系统代理状态失败: {exc}")
            return {}

    if system == "Linux":
        import os
        return {
            "env": {
                name: os.environ.get(name)
                for name in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"]
            }
        }

    return {}


def _save_system_proxy_backup(host: str, port: int) -> None:
    existing_backup = _read_system_proxy_backup()
    if _backup_app_proxy_matches(existing_backup, host, port):
        return

    try:
        state = get_system_proxy_state(expected_port=port, expected_host=host)
        if state.get("isCurrentApp"):
            return

        system = platform.system()
        captured_state = _capture_system_proxy_state(system)
        if not captured_state:
            return

        _write_system_proxy_backup({
            "system": system,
            "app_proxy": {
                "host": _normalize_proxy_host(host),
                "port": port,
            },
            "state": captured_state,
        })
    except Exception as exc:
        logger.warning(f"保存系统代理备份失败: {exc}")


def _restore_macos_proxy_state(state: dict[str, Any]) -> bool:
    services = state.get("services")
    if not isinstance(services, list) or not services:
        return False

    for item in services:
        service = item.get("service")
        if not service:
            continue
        for key, set_command, state_command in (
            ("web", "-setwebproxy", "-setwebproxystate"),
            ("secure", "-setsecurewebproxy", "-setsecurewebproxystate"),
        ):
            proxy_state = item.get(key) or {}
            if proxy_state.get("active"):
                target = _proxy_to_host_port(proxy_state.get("proxy"))
                if not target:
                    logger.warning(f"无法恢复 macOS {key} 代理，备份值无效: {proxy_state.get('proxy')}")
                    return False
                proxy_host, proxy_port = target
                _run_networksetup([set_command, service, proxy_host, str(proxy_port)])
                _run_networksetup([state_command, service, "on"])
            else:
                _run_networksetup([state_command, service, "off"])
    return True


def _restore_windows_proxy_state(state: dict[str, Any]) -> bool:
    try:
        import ctypes
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            0,
            winreg.KEY_WRITE,
        ) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1 if state.get("enabled") else 0)
            if state.get("server"):
                winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, str(state.get("server")))
            else:
                winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, "")
            if state.get("override") is not None:
                winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, str(state.get("override")))

        ctypes.windll.wininet.InternetSetOptionW(0, 37, 0, 0)
        ctypes.windll.wininet.InternetSetOptionW(0, 39, 0, 0)
        return True
    except Exception as exc:
        logger.error(f"恢复 Windows 系统代理失败: {exc}")
        return False


def _restore_linux_proxy_state(state: dict[str, Any]) -> bool:
    import os

    env_state = state.get("env") or {}
    for name in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"]:
        value = env_state.get(name)
        if value:
            os.environ[name] = str(value)
        else:
            os.environ.pop(name, None)
    return True


def _restore_system_proxy_backup(expected_port: Optional[int], expected_host: Optional[str]) -> Optional[bool]:
    if expected_port is None:
        return None

    payload = _read_system_proxy_backup()
    if not payload or payload.get("system") != platform.system():
        return None
    if not _backup_app_proxy_matches(payload, expected_host, expected_port):
        return None

    state = get_system_proxy_state(expected_port=expected_port, expected_host=expected_host)
    if not state.get("isCurrentApp"):
        return None

    restore_state = payload.get("state") if isinstance(payload.get("state"), dict) else {}
    system = platform.system()
    if system == "Darwin":
        restored = _restore_macos_proxy_state(restore_state)
    elif system == "Windows":
        restored = _restore_windows_proxy_state(restore_state)
    elif system == "Linux":
        restored = _restore_linux_proxy_state(restore_state)
    else:
        restored = False

    if restored:
        _clear_system_proxy_backup()
        return True

    logger.warning("系统代理备份恢复失败，回退为关闭当前应用代理")
    return None


def _get_macos_network_services() -> list[str]:
    try:
        result = _run_networksetup(["-listallnetworkservices"])
        services: list[str] = []
        for line in result.stdout.splitlines():
            name = line.strip()
            if not name or name.startswith("An asterisk"):
                continue
            services.append(name.lstrip("*").strip())
        return services
    except Exception as e:
        logger.warning(f"获取 macOS 网络服务失败: {e}")
        return []


def _get_macos_default_service() -> Optional[str]:
    try:
        route_result = subprocess.run(
            ["route", "get", "default"],
            capture_output=True,
            text=True,
            check=True,
        )
        interface = None
        for line in route_result.stdout.splitlines():
            line = line.strip()
            if line.startswith("interface:"):
                interface = line.split(":", 1)[1].strip()
                break
        if not interface:
            return None

        hardware_result = _run_networksetup(["-listallhardwareports"])
        current_service = None
        for line in hardware_result.stdout.splitlines():
            line = line.strip()
            if line.startswith("Hardware Port:"):
                current_service = line.split(":", 1)[1].strip()
            elif line.startswith("Device:") and current_service:
                device = line.split(":", 1)[1].strip()
                if device == interface:
                    return current_service
    except Exception as e:
        logger.warning(f"获取 macOS 默认网络服务失败: {e}")
    return None


def _get_macos_target_services() -> list[str]:
    services = _get_macos_network_services()
    default_service = _get_macos_default_service()
    if default_service:
        return [default_service]
    if "Wi-Fi" in services:
        return ["Wi-Fi"]
    return services[:1]


def _get_macos_service_proxy(service: str, secure: bool = False) -> tuple[bool, Optional[str]]:
    command = "-getsecurewebproxy" if secure else "-getwebproxy"
    try:
        result = _run_networksetup([command, service])
        enabled = "Enabled: Yes" in result.stdout
        server = None
        port = None
        for line in result.stdout.strip().split("\n"):
            if line.startswith("Server:"):
                server = line.split(":", 1)[1].strip()
            elif line.startswith("Port:"):
                port = line.split(":", 1)[1].strip()
        if enabled and server and port:
            return True, f"{server}:{port}"
    except Exception as e:
        logger.debug(f"读取 macOS 代理状态失败 ({service}, secure={secure}): {e}")
    return False, None


def _get_macos_proxy_status() -> tuple[bool, Optional[str], Optional[str]]:
    """获取macOS代理状态"""
    services = _get_macos_target_services() or _get_macos_network_services()
    for service in services:
        web_active, web_proxy = _get_macos_service_proxy(service, secure=False)
        secure_active, secure_proxy = _get_macos_service_proxy(service, secure=True)
        parts = []
        if web_active and web_proxy:
            parts.append(f"http={web_proxy}")
        if secure_active and secure_proxy:
            parts.append(f"https={secure_proxy}")
        if parts:
            return True, ";".join(parts), service
    return False, None, services[0] if services else None

def _set_macos_proxy(host: str, port: int) -> bool:
    """设置macOS代理"""
    try:
        # 如果host是0.0.0.0，则使用127.0.0.1作为系统代理地址
        proxy_host = "127.0.0.1" if host == "0.0.0.0" else host

        services = _get_macos_target_services()
        if not services:
            logger.error("未找到可设置代理的 macOS 网络服务")
            return False

        service = services[0]
        subprocess.run(["networksetup", "-setwebproxy", service, proxy_host, str(port)], check=True)
        subprocess.run(["networksetup", "-setsecurewebproxy", service, proxy_host, str(port)], check=True)
        subprocess.run(["networksetup", "-setwebproxystate", service, "on"], check=True)
        subprocess.run(["networksetup", "-setsecurewebproxystate", service, "on"], check=True)
        logger.info(f"macOS 系统代理已设置到网络服务: {service}")
        return True
    except Exception as e:
        logger.error(f"设置 macOS 系统代理失败: {e}")
        return False

def _unset_macos_proxy(expected_port: Optional[int] = None, expected_host: Optional[str] = None) -> bool:
    """取消macOS代理"""
    try:
        services = _get_macos_network_services()
        if not services:
            return True

        for service in services:
            web_active, web_proxy = _get_macos_service_proxy(service, secure=False)
            secure_active, secure_proxy = _get_macos_service_proxy(service, secure=True)
            active_proxies = [
                proxy
                for active, proxy in ((web_active, web_proxy), (secure_active, secure_proxy))
                if active and proxy
            ]
            if expected_port is not None and active_proxies and not all(
                _should_unset_proxy(proxy, expected_port, expected_host)
                for proxy in active_proxies
            ):
                logger.info(f"跳过 macOS 代理关闭，网络服务包含非当前应用代理: {service}")
                continue

            if web_active and _should_unset_proxy(web_proxy, expected_port, expected_host):
                subprocess.run(["networksetup", "-setwebproxystate", service, "off"], check=True)
                logger.info(f"已关闭 macOS HTTP 代理: {service}")
            if secure_active and _should_unset_proxy(secure_proxy, expected_port, expected_host):
                subprocess.run(["networksetup", "-setsecurewebproxystate", service, "off"], check=True)
                logger.info(f"已关闭 macOS HTTPS 代理: {service}")
        return True
    except Exception as e:
        logger.error(f"取消 macOS 系统代理失败: {e}")
        return False

def _get_windows_proxy_status() -> tuple[bool, str]:
    """获取Windows代理状态"""
    try:
        import winreg
        
        # 读取注册表
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                           r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
            proxy_enable = winreg.QueryValueEx(key, "ProxyEnable")[0]
            
            if proxy_enable:
                proxy_server = winreg.QueryValueEx(key, "ProxyServer")[0]
                return True, proxy_server
            
        return False, None
    except Exception:
        return False, None

def _set_windows_proxy(host: str, port: int) -> bool:
    """设置Windows代理"""
    try:
        import winreg
        
        # 如果host是0.0.0.0，则使用127.0.0.1作为系统代理地址
        proxy_host = "127.0.0.1" if host == "0.0.0.0" else host
        proxy_server = f"{proxy_host}:{port}"
        
        # 写入注册表
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                           r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                           0, winreg.KEY_WRITE) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, proxy_server)
        
        # 刷新设置
        import ctypes
        ctypes.windll.wininet.InternetSetOptionW(0, 37, 0, 0)
        ctypes.windll.wininet.InternetSetOptionW(0, 39, 0, 0)
        
        return True
    except Exception:
        return False

def _unset_windows_proxy(expected_port: Optional[int] = None, expected_host: Optional[str] = None) -> bool:
    """取消Windows代理"""
    try:
        import winreg

        is_active, proxy_server = _get_windows_proxy_status()
        if expected_port is not None and is_active and not _verify_proxy_target(proxy_server or "", expected_port, expected_host):
            return True
        
        # 写入注册表
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                           r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                           0, winreg.KEY_WRITE) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
        
        # 刷新设置
        import ctypes
        ctypes.windll.wininet.InternetSetOptionW(0, 37, 0, 0)
        ctypes.windll.wininet.InternetSetOptionW(0, 39, 0, 0)
        
        return True
    except Exception:
        return False

def _get_linux_proxy_status() -> tuple[bool, str]:
    """获取Linux代理状态"""
    try:
        import os
        
        # 检查环境变量
        http_proxy = os.environ.get('http_proxy') or os.environ.get('HTTP_PROXY')
        https_proxy = os.environ.get('https_proxy') or os.environ.get('HTTPS_PROXY')
        
        if http_proxy:
            return True, http_proxy
        elif https_proxy:
            return True, https_proxy
        
        return False, None
    except Exception:
        return False, None

def _set_linux_proxy(host: str, port: int) -> bool:
    """设置Linux代理"""
    try:
        import os
        
        # 如果host是0.0.0.0，则使用127.0.0.1作为系统代理地址
        proxy_host = "127.0.0.1" if host == "0.0.0.0" else host
        proxy_url = f"http://{proxy_host}:{port}"
        
        # 设置环境变量
        os.environ['http_proxy'] = proxy_url
        os.environ['https_proxy'] = proxy_url
        os.environ['HTTP_PROXY'] = proxy_url
        os.environ['HTTPS_PROXY'] = proxy_url

        return True
    except Exception:
        return False

def _unset_linux_proxy(expected_port: Optional[int] = None, expected_host: Optional[str] = None) -> bool:
    """取消Linux代理"""
    try:
        import os

        is_active, proxy_server = _get_linux_proxy_status()
        if expected_port is not None and is_active and not _verify_proxy_target(proxy_server or "", expected_port, expected_host):
            return True
        
        # 清除环境变量
        for var in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY']:
            if var in os.environ:
                del os.environ[var]
        
        return True
    except Exception:
        return False
