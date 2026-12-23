#!/usr/bin/env python3
"""
证书管理 API 路由
"""

from fastapi import APIRouter, HTTPException, Response, Request
from fastapi.responses import HTMLResponse, FileResponse
from typing import Dict, Any
import logging
import html
import ipaddress
import os
import platform
import re
import subprocess
from pathlib import Path
from app.utils.cert_manager import cert_manager
from app.config import settings
from app.utils.network import discover_local_ipv4

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cert", tags=["证书管理"])

FRIENDLY_CERT_BASENAME = "NetProxy-Pro-CA"
_SAFE_DNS_HOST_RE = re.compile(r"^[A-Za-z0-9.-]+$")


def _split_host_header(host_header: str | None) -> tuple[str, int]:
    """解析 Host 头，保留用户实际访问证书页的端口。"""
    fallback = f"localhost:{settings.port}"
    host = (host_header or fallback).strip() or fallback

    if host.startswith("["):
        closing = host.find("]")
        if closing != -1:
            hostname = host[1:closing]
            port_part = host[closing + 2:] if host[closing + 1:closing + 2] == ":" else ""
            try:
                return hostname, int(port_part) if port_part else settings.port
            except ValueError:
                return hostname, settings.port

    if ":" in host:
        hostname, port_part = host.rsplit(":", 1)
        try:
            return hostname, int(port_part)
        except ValueError:
            return hostname, settings.port

    return host, settings.port


def _safe_hostname_for_links(hostname: str | None) -> str:
    candidate = str(hostname or "").strip().strip("[]").rstrip(".")
    if not candidate:
        return "localhost"
    try:
        return ipaddress.ip_address(candidate).compressed
    except ValueError:
        pass
    if _SAFE_DNS_HOST_RE.fullmatch(candidate):
        return candidate.lower()
    return "localhost"


def _format_host_port_for_url(hostname: str | None, port: int) -> str:
    safe_host = _safe_hostname_for_links(hostname)
    try:
        parsed_ip = ipaddress.ip_address(safe_host)
        if parsed_ip.version == 6:
            return f"[{parsed_ip.compressed}]:{port}"
    except ValueError:
        pass
    return f"{safe_host}:{port}"


def _is_loopback_hostname(hostname: str | None) -> bool:
    safe_host = _safe_hostname_for_links(hostname)
    if safe_host == "localhost":
        return True
    try:
        return ipaddress.ip_address(safe_host).is_loopback
    except ValueError:
        return False


def _discover_local_ipv4_for_cert_page() -> str | None:
    return discover_local_ipv4()


def _certificate_access_context(request: Request | None = None) -> tuple[str, str, int]:
    """Build certificate links from the current request, replacing loopback with LAN IP when possible."""
    host_header = request.headers.get("host") if request else None
    hostname, port = _split_host_header(host_header)
    if _is_loopback_hostname(hostname):
        local_ip = _discover_local_ipv4_for_cert_page()
        hostname = local_ip or hostname
    host = _format_host_port_for_url(hostname, port)
    return f"http://{host}", _safe_hostname_for_links(hostname), port


def _certificate_mobile_access_payload(base_url: str, hostname: str, port: int) -> Dict[str, Any]:
    proxy_host_port = _format_host_port_for_url(hostname, settings.proxy_port)
    return {
        "host": hostname,
        "app_port": port,
        "proxy_port": settings.proxy_port,
        "proxy_address": proxy_host_port,
        "web_interface": base_url,
        "certificate_url": f"{base_url}/api/cert/mitm.it",
        "mitm_it_url": f"{base_url}/mitm.it",
        "lan_ip_available": not _is_loopback_hostname(hostname),
    }


def _get_certificate_content() -> bytes:
    cert_manager.ensure_certificates_exist()
    cert_content = cert_manager.get_certificate_for_download("pem")
    if cert_content is None:
        raise HTTPException(status_code=404, detail="证书不存在")
    return cert_content


def _write_friendly_certificate(directory: Path | None = None) -> Path:
    cert_content = _get_certificate_content()
    target_dir = directory or cert_manager.cert_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    cert_path = target_dir / f"{FRIENDLY_CERT_BASENAME}.cer"
    cert_path.write_bytes(cert_content)
    return cert_path


def _get_downloads_dir() -> Path:
    downloads_dir = Path.home() / "Downloads"
    downloads_dir.mkdir(parents=True, exist_ok=True)
    return downloads_dir


def _reveal_in_finder(path: Path) -> bool:
    if platform.system() != "Darwin":
        return False
    subprocess.Popen(
        ["open", "-R", str(path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def _open_certificate_with_system_installer(cert_path: Path) -> Dict[str, Any]:
    """打开系统证书安装入口，但不静默写入系统信任库。"""
    system_name = platform.system()

    if system_name == "Darwin":
        subprocess.Popen(
            ["open", str(cert_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return {
            "platform": "macOS",
            "installer": "钥匙串访问",
            "trust_store": "登录或系统钥匙串",
            "steps": [
                "在系统弹出的证书窗口或钥匙串访问中选择添加证书。",
                "找到名为 mitmproxy 的证书并双击；下载文件名为 NetProxy-Pro-CA.cer。",
                "展开“信任”，将“使用此证书时”改为“始终信任”。",
                "关闭窗口，并按 macOS 提示输入密码或使用 Touch ID 保存。",
            ],
        }

    if system_name == "Windows":
        try:
            subprocess.Popen(
                ["rundll32.exe", "cryptext.dll,CryptExtOpenCER", str(cert_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            startfile = getattr(os, "startfile", None)
            if startfile is None:
                raise
            startfile(str(cert_path))

        return {
            "platform": "Windows",
            "installer": "Windows 证书安装向导",
            "trust_store": "受信任的根证书颁发机构",
            "steps": [
                "在系统打开的证书窗口点击“安装证书”。",
                "选择“当前用户”即可；如需全机生效可选择“本地计算机”并按 UAC 提示允许。",
                "选择“将所有的证书都放入下列存储”，浏览并选择“受信任的根证书颁发机构”。",
                "确认安装，并在 Windows 安全警告中选择“是”。",
            ],
        }

    raise HTTPException(status_code=400, detail=f"当前系统暂不支持自动打开证书安装入口: {system_name}")

@router.get("/info")
async def get_certificate_info(request: Request) -> Dict[str, Any]:
    """获取证书信息"""
    try:
        # 确保证书存在
        cert_manager.ensure_certificates_exist()
        
        # 获取证书信息
        info = cert_manager.get_certificate_info()
        
        # 添加下载链接：从当前请求推导可访问地址，本机访问时优先返回局域网地址，便于手机安装证书。
        base_url, hostname, port = _certificate_access_context(request)
        info["download_urls"] = cert_manager.get_certificate_urls(base_url)
        info["mobile_access"] = _certificate_mobile_access_payload(base_url, hostname, port)
        
        return {
            "success": True,
            "data": info
        }
    except Exception as e:
        logger.error(f"获取证书信息失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取证书信息失败: {str(e)}")

@router.post("/generate")
async def generate_certificates() -> Dict[str, Any]:
    """生成证书"""
    try:
        logger.info("开始生成证书...")
        
        # 生成证书
        success = cert_manager.ensure_certificates_exist()
        
        if success:
            info = cert_manager.get_certificate_info()
            return {
                "success": True,
                "message": "证书生成成功",
                "data": info
            }
        else:
            raise HTTPException(status_code=500, detail="证书生成失败")
            
    except Exception as e:
        logger.error(f"生成证书失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成证书失败: {str(e)}")

@router.get("/download/{format_type}")
async def download_certificate(format_type: str):
    """下载证书文件 - 统一使用PEM格式"""
    try:
        cert_content = _get_certificate_content()
        
        normalized_format = format_type.lower()
        is_cert_file = normalized_format in {"cer", "crt", "cert"}
        filename = f"{FRIENDLY_CERT_BASENAME}.cer" if is_cert_file else f"{FRIENDLY_CERT_BASENAME}.pem"
        media_type = "application/x-x509-ca-cert" if is_cert_file else "application/x-pem-file"

        # 证书内容保持不变，仅根据使用场景调整下载文件名，macOS 对 .cer 更友好
        return Response(
            content=cert_content,
            media_type=media_type,
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载证书失败: {e}")
        raise HTTPException(status_code=500, detail=f"下载证书失败: {str(e)}")

@router.post("/save-local")
async def save_certificate_to_downloads() -> Dict[str, Any]:
    """将证书保存到本机下载目录，并在 macOS Finder 中显示"""
    try:
        cert_path = _write_friendly_certificate(_get_downloads_dir())
        revealed = _reveal_in_finder(cert_path)

        return {
            "success": True,
            "message": "证书已保存到下载目录",
            "data": {
                "certificate_path": str(cert_path),
                "filename": cert_path.name,
                "display_name": "NetProxy Pro CA",
                "keychain_subject": "mitmproxy",
                "revealed": revealed,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"保存证书到下载目录失败: {e}")
        raise HTTPException(status_code=500, detail=f"保存证书到下载目录失败: {str(e)}")

@router.post("/open-installer")
async def open_certificate_installer() -> Dict[str, Any]:
    """在本机打开系统证书安装入口，由用户确认后完成信任。"""
    try:
        # 保存到下载目录，避免 WKWebView 下载行为不明确；证书内容保持不变
        install_cert_path = _write_friendly_certificate(_get_downloads_dir())
        installer_info = _open_certificate_with_system_installer(install_cert_path)

        return {
            "success": True,
            "message": "已打开系统证书安装入口",
            "data": {
                **installer_info,
                "certificate_path": str(install_cert_path),
                "filename": install_cert_path.name,
                "display_name": "NetProxy Pro CA",
                "keychain_subject": "mitmproxy",
                "requires_user_approval": True,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"打开证书安装入口失败: {e}")
        raise HTTPException(status_code=500, detail=f"打开证书安装入口失败: {str(e)}")

@router.get("/mitm.it", response_class=HTMLResponse)
async def mitm_it_page(request: Request):
    """mitm.it 证书下载页面"""
    try:
        # 确保证书存在
        cert_manager.ensure_certificates_exist()
        
        # 获取证书信息
        info = cert_manager.get_certificate_info()
        
        # 动态获取当前请求的 host，支持移动端访问；端口跟随当前后端配置。
        base_url, _, _ = _certificate_access_context(request)
        download_urls = cert_manager.get_certificate_urls(base_url)
        escaped_cert_dir = html.escape(str(info["cert_dir"]))
        escaped_base_url = html.escape(base_url, quote=True)
        escaped_cer_url = html.escape(download_urls["cer"], quote=True)
        escaped_pem_url = html.escape(download_urls["pem"], quote=True)
        
        html_content = f"""
        <!DOCTYPE html>
        <html lang="zh-CN">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>NetProxy Pro - 证书下载</title>
            <style>
                body {{
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                    max-width: 800px;
                    margin: 0 auto;
                    padding: 20px;
                    background-color: #f5f5f5;
                }}
                .container {{
                    background: white;
                    border-radius: 10px;
                    padding: 30px;
                    box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                }}
                h1 {{
                    color: #333;
                    text-align: center;
                    margin-bottom: 30px;
                }}
                .platform {{
                    margin: 20px 0;
                    padding: 20px;
                    border: 1px solid #ddd;
                    border-radius: 8px;
                    background: #f9f9f9;
                }}
                .platform h3 {{
                    margin-top: 0;
                    color: #2c3e50;
                }}
                .download-btn {{
                    display: inline-block;
                    padding: 10px 20px;
                    background: #007bff;
                    color: white;
                    text-decoration: none;
                    border-radius: 5px;
                    margin: 5px;
                    transition: background 0.3s;
                }}
                .download-btn:hover {{
                    background: #0056b3;
                }}
                .warning {{
                    background: #fff3cd;
                    border: 1px solid #ffeaa7;
                    color: #856404;
                    padding: 15px;
                    border-radius: 5px;
                    margin: 20px 0;
                }}
                .success {{
                    background: #d4edda;
                    border: 1px solid #c3e6cb;
                    color: #155724;
                    padding: 15px;
                    border-radius: 5px;
                    margin: 20px 0;
                }}
                .step {{
                    margin: 10px 0;
                    padding: 10px;
                    background: #e9ecef;
                    border-radius: 5px;
                }}
                .cert-info {{
                    background: #f8f9fa;
                    padding: 15px;
                    border-radius: 5px;
                    margin: 20px 0;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🔐 NetProxy Pro 证书下载</h1>
                
                <div class="success">
                    <strong>✅ 证书状态:</strong> 证书已准备就绪，可以下载安装
                </div>
                
                <div class="cert-info">
                    <h3>📋 证书信息</h3>
                    <p><strong>证书目录:</strong> {escaped_cert_dir}</p>
                    <p><strong>PEM 证书:</strong> {'✅ 存在' if info['ca_cert_exists'] else '❌ 不存在'}</p>
                </div>
                
                <div class="warning">
                    <strong>⚠️ 重要提示:</strong> 安装证书后，NetProxy Pro 将能够拦截和查看您的 HTTPS 流量。请确保您信任此代理服务。
                </div>
                
                <!-- 通用证书下载 -->
                <div class="platform">
                    <h3>📱 通用证书下载</h3>
                    <div class="step">
                    <strong>NetProxy Pro CA 证书:</strong> 适用于所有设备（Android、iOS、Windows、macOS）
                    <br><a href="{escaped_cer_url}" class="download-btn">下载 NetProxy-Pro-CA.cer</a>
                    <a href="{escaped_pem_url}" class="download-btn">下载 PEM 版本</a>
                    <p style="margin: 8px 0 0; color: #666;">说明：为保持已安装设备继续可用，证书主体仍可能显示为 mitmproxy。</p>
                    </div>
                    <div class="step">
                        <strong>安装指南:</strong>
                        <ul>
                            <li><strong>Android:</strong> 设置 → 安全 → 加密与凭据 → 从存储设备安装</li>
                            <li><strong>iOS:</strong> 设置 → 通用 → VPN与设备管理 → 安装证书</li>
                            <li><strong>Windows:</strong> 双击证书文件 → 安装到"受信任的根证书颁发机构"</li>
                            <li><strong>macOS:</strong> 双击 NetProxy-Pro-CA.cer → 钥匙串访问 → 找到 mitmproxy 证书 → 信任设置</li>
                            <li><strong>浏览器:</strong> 设置 → 隐私和安全 → 管理证书 → 导入</li>
                        </ul>
                    </div>
                </div>
                
                <div class="warning">
                    <strong>🔧 安装后验证:</strong>
                    <ol>
                        <li>重启浏览器或应用</li>
                        <li>访问 HTTPS 网站测试</li>
                        <li>在 NetProxy Pro 中查看是否能够捕获 HTTPS 请求</li>
                    </ol>
                </div>
                
                <div style="text-align: center; margin-top: 30px; color: #666;">
                    <p>NetProxy Pro - 智能网络代理测试平台</p>
                    <p><a href="{escaped_base_url}">返回主页</a> | <a href="{escaped_base_url}/docs">API 文档</a></p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return HTMLResponse(content=html_content)
        
    except Exception as e:
        logger.error(f"生成 mitm.it 页面失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成页面失败: {str(e)}")

@router.get("/status")
async def get_certificate_status() -> Dict[str, Any]:
    """获取证书状态 - 统一使用PEM格式"""
    try:
        info = cert_manager.get_certificate_info()
        
        return {
            "success": True,
            "data": {
                "certificates_exist": info["ca_cert_exists"] and info["ca_key_exists"],
                "pem_available": info["ca_cert_exists"],
                "cert_dir": info["cert_dir"]
            }
        }
    except Exception as e:
        logger.error(f"获取证书状态失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取证书状态失败: {str(e)}")
