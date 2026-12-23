from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON
from sqlalchemy.sql import func
from .database import Base

class PendingHostMapping(Base):
    """
    待处理的 Host 映射表
    自动捕获访问频繁的域名和对应 IP，建议用户添加到环境配置
    """
    __tablename__ = "pending_host_mappings"
    
    id = Column(Integer, primary_key=True, index=True)
    domain = Column(String(255), nullable=False, unique=True, index=True, comment="域名")
    resolved_ips = Column(JSON, nullable=True, comment="解析到的IP列表（JSON数组）")
    access_count = Column(Integer, default=1, comment="访问次数")
    first_seen = Column(DateTime, default=func.now(), comment="首次发现时间")
    last_seen = Column(DateTime, default=func.now(), onupdate=func.now(), comment="最后访问时间")
    is_ignored = Column(Boolean, default=False, comment="是否已忽略")
    is_added = Column(Boolean, default=False, comment="是否已添加到环境")
    
    def __repr__(self):
        return f"<PendingHostMapping(domain='{self.domain}', count={self.access_count}, ips={self.resolved_ips})>"


class AutoCaptureConfig(Base):
    """
    自动捕获配置表
    """
    __tablename__ = "auto_capture_config"
    
    id = Column(Integer, primary_key=True, index=True)
    enabled = Column(Boolean, default=True, comment="是否启用自动捕获")
    access_threshold = Column(Integer, default=10, comment="访问阈值（访问次数达到此值时提示）")
    ignored_domains = Column(JSON, nullable=True, comment="忽略的域名列表（JSON数组）")
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    def __repr__(self):
        return f"<AutoCaptureConfig(enabled={self.enabled}, threshold={self.access_threshold})>"

