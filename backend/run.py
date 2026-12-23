#!/usr/bin/env python3
"""
NetProxy Pro 启动脚本
"""
import uvicorn
import sys
import os
from urllib.parse import urlsplit, urlunsplit
from app.config import settings

def masked_database_url() -> str:
    """打印启动信息时避免泄露数据库密码。"""
    url = settings.database_url
    parsed = urlsplit(url)
    if not parsed.password:
        return url
    username = parsed.username or ""
    hostname = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"{username}:***@{hostname}{port}"
    return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))

def print_startup_info():
    """打印启动信息"""
    print("🚀 Starting NetProxy Pro...")
    print(f"📊 App: {settings.app_name} v{settings.app_version}")
    print(f"🌐 API: http://{settings.host}:{settings.port}")
    print(f"📖 Docs: http://{settings.host}:{settings.port}/docs")
    print(f"🔧 Proxy: {settings.proxy_host}:{settings.proxy_port}")
    print(f"💾 Database: {settings.database_type} - {masked_database_url()}")
    print(f"🔐 Debug Mode: {'ON' if settings.debug else 'OFF'}")
    print(f"📝 Log Level: {settings.log_level}")
    print("-" * 60)

def check_environment():
    """检查运行环境"""
    # 检查Python版本
    if sys.version_info < (3, 8):
        print("❌ Error: Python 3.8+ is required")
        sys.exit(1)
    
    # 检查必要的目录
    cert_dir = os.path.abspath(settings.actual_cert_dir)
    if not os.path.exists(cert_dir):
        os.makedirs(cert_dir)
        print(f"📁 Created certificate directory: {cert_dir}")
    
    print("✅ Environment check passed")

if __name__ == "__main__":
    try:
        # 检查环境
        check_environment()
        
        # 打印启动信息
        print_startup_info()
        
        # 启动服务器
        uvicorn.run(
            "app.main:app",
            host=settings.host,
            port=settings.port,
            reload=settings.debug,
            log_level=settings.log_level.lower(),
            access_log=settings.debug,
            reload_dirs=["app"] if settings.debug else None
        )
        
    except KeyboardInterrupt:
        print("\n👋 NetProxy Pro stopped by user")
    except Exception as e:
        print(f"❌ Error starting NetProxy Pro: {e}")
        sys.exit(1)
