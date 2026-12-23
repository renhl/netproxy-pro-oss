#!/usr/bin/env python3
"""
证书管理模块
用于生成、管理和分发 mitmproxy 证书
"""

import os
import ssl
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Tuple
import logging
from mitmproxy.certs import CertStore

logger = logging.getLogger(__name__)

class CertManager:
    """证书管理器 - 直接使用 mitmproxy 官方证书"""
    
    def __init__(self, cert_dir: str = None):
        """
        初始化证书管理器

        Args:
            cert_dir: 证书存储目录，默认为当前目录下的 certificates/
        """
        if cert_dir:
            self.cert_dir = Path(cert_dir)
        else:
            self.cert_dir = Path(os.getcwd()) / "certificates"

        # 确保证书目录存在
        self.cert_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Certificate directory: {self.cert_dir}")

        # 证书文件路径 - 使用 mitmproxy 官方证书文件名
        self.ca_cert_path = self.cert_dir / "mitmproxy-ca-cert.pem"
        self.ca_key_path = self.cert_dir / "mitmproxy-ca.pem"  # mitmproxy 官方密钥文件名

    def generate_ca_certificate(self) -> bool:
        """
        确保 mitmproxy 官方证书存在
        
        Returns:
            bool: 证书是否存在或生成成功
        """
        try:
            logger.info("检查 mitmproxy 官方证书...")
            
            # 如果证书已存在，直接返回成功
            if self.ca_cert_path.exists() and self.ca_key_path.exists():
                logger.info("mitmproxy 官方证书已存在")
                return True
            
            # 直接调用 mitmproxy 官方证书存储生成逻辑，避免为了生成 CA 临时占用监听端口。
            CertStore.create_store(
                self.cert_dir,
                "mitmproxy",
                key_size=2048,
                organization="mitmproxy",
                cn="mitmproxy",
            )

            if self.ca_cert_path.exists() and self.ca_key_path.exists():
                logger.info("mitmproxy 官方证书生成成功")
                return True

            logger.warning("mitmproxy 证书生成后未找到预期文件，尝试备用方案")
            return False
                
        except Exception as e:
            logger.error(f"证书生成异常: {e}")
            return False
    
    def generate_certificate_with_openssl(self) -> bool:
        """
        使用 OpenSSL 生成符合 mitmproxy 格式的 CA 证书（备用方案）
        
        mitmproxy 需要的格式：
        - mitmproxy-ca.pem: 包含私钥和证书（PEM 格式，按顺序）
        - mitmproxy-ca-cert.pem: 仅包含证书
        
        Returns:
            bool: 生成是否成功
        """
        try:
            logger.info("使用 OpenSSL 生成 mitmproxy 兼容的 CA 证书...")
            
            # 临时文件路径
            temp_key = self.cert_dir / "temp-key.pem"
            temp_cert = self.cert_dir / "temp-cert.pem"
            
            # 1. 生成私钥
            key_cmd = [
                "openssl", "genrsa", "-out", str(temp_key), "2048"
            ]
            subprocess.run(key_cmd, check=True, capture_output=True)
            
            # 2. 生成证书
            cert_cmd = [
                "openssl", "req", "-new", "-x509", "-key", str(temp_key),
                "-out", str(temp_cert), "-days", "3650",
                "-subj", "/C=CN/ST=Beijing/L=Beijing/O=mitmproxy/OU=IT/CN=mitmproxy"
            ]
            subprocess.run(cert_cmd, check=True, capture_output=True)
            
            # 3. 创建 mitmproxy-ca.pem（私钥 + 证书）
            with open(self.ca_key_path, 'w') as f_out:
                # 先写入私钥
                with open(temp_key, 'r') as f_key:
                    f_out.write(f_key.read())
                # 再写入证书
                with open(temp_cert, 'r') as f_cert:
                    f_out.write(f_cert.read())
            
            # 4. 创建 mitmproxy-ca-cert.pem（仅证书）
            with open(self.ca_cert_path, 'w') as f_out:
                with open(temp_cert, 'r') as f_cert:
                    f_out.write(f_cert.read())
            
            # 5. 清理临时文件
            temp_key.unlink()
            temp_cert.unlink()
            
            logger.info("✅ OpenSSL CA 证书生成成功（mitmproxy 兼容格式）")
            return True
            
        except subprocess.CalledProcessError as e:
            logger.error(f"OpenSSL 证书生成失败: {e}")
            return False
        except Exception as e:
            logger.error(f"OpenSSL 证书生成异常: {e}")
            return False
    
    def ensure_certificates_exist(self) -> bool:
        """
        确保证书存在，如果不存在则生成
        
        优先级：
        1. 使用已存在的证书（打包时预生成）
        2. 尝试使用 mitmproxy 生成
        3. 尝试使用 OpenSSL 生成
        4. 返回 False，让 mitmproxy 使用默认证书
        
        Returns:
            bool: 证书是否存在或生成成功
        """
        # 优先使用预生成的证书
        if self.ca_cert_path.exists() and self.ca_key_path.exists():
            cert_size = self.ca_cert_path.stat().st_size
            key_size = self.ca_key_path.stat().st_size
            logger.info(f"✅ 使用预生成的 CA 证书 (cert: {cert_size} bytes, key: {key_size} bytes)")
            return True
        
        logger.info("证书不存在，尝试生成...")
        
        # 尝试使用 mitmproxy 生成
        if self.generate_ca_certificate():
            return True
        
        # 如果 mitmproxy 失败，尝试使用 OpenSSL
        logger.warning("mitmproxy 证书生成失败，尝试使用 OpenSSL")
        if self.generate_certificate_with_openssl():
            return True
        
        # 所有方法都失败，返回 False
        logger.warning("所有证书生成方法都失败，将使用 mitmproxy 默认证书")
        return False
    
    def get_certificate_info(self) -> dict:
        """
        获取证书信息
        
        Returns:
            dict: 证书信息
        """
        info = {
            "cert_dir": str(self.cert_dir),
            "ca_cert_exists": self.ca_cert_path.exists(),
            "ca_key_exists": self.ca_key_path.exists(),
            "cert_files": []
        }
        
        if self.ca_cert_path.exists():
            try:
                # 读取证书信息
                with open(self.ca_cert_path, 'r') as f:
                    cert_content = f.read()
                
                # 验证证书格式
                if cert_content.startswith('-----BEGIN CERTIFICATE-----'):
                    info["cert_files"].append({
                        "name": "CA Certificate (PEM)",
                        "path": str(self.ca_cert_path),
                        "size": self.ca_cert_path.stat().st_size,
                        "format": "PEM"
                    })
                else:
                    logger.warning("证书文件格式不正确")
                
            except Exception as e:
                logger.error(f"读取证书信息失败: {e}")
        
        
        return info
    
    def get_certificate_for_download(self, format_type: str = "pem") -> Optional[bytes]:
        """
        获取用于下载的证书内容 - 统一使用PEM格式
        
        Args:
            format_type: 证书格式 (统一为pem)
            
        Returns:
            bytes: 证书内容，如果不存在返回 None
        """
        if self.ca_cert_path.exists():
            return self.ca_cert_path.read_bytes()
        
        return None
    
    def get_certificate_urls(self, base_url: Optional[str] = None) -> dict:
        """
        获取证书下载链接 - 统一使用PEM格式
        
        Args:
            base_url: 基础URL
            
        Returns:
            dict: 证书下载链接
        """
        if not base_url:
            base_url = f"http://localhost:{settings.port}"

        return {
            "pem": f"{base_url}/api/cert/download/pem",
            "cer": f"{base_url}/api/cert/download/cer",
            "certificate_page": f"{base_url}/api/cert/mitm.it",
            "mitm_it": f"{base_url}/mitm.it"
        }

# 全局证书管理器实例（使用用户数据目录存储证书，避免写入只读的 app bundle）
from app.config import settings
cert_manager = CertManager(cert_dir=settings.actual_cert_dir)
