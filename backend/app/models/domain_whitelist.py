"""
域名白名单数据模型
"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.sql import func
from app.models.database import Base

class DomainWhitelist(Base):
    """域名白名单配置"""
    __tablename__ = "np_domain_whitelist"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    domain_pattern = Column(String(255), nullable=False, comment="域名模式，支持通配符")
    description = Column(Text, comment="描述")
    is_enabled = Column(Boolean, default=True, comment="是否启用")
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "domain_pattern": self.domain_pattern,
            "description": self.description,
            "is_enabled": self.is_enabled,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }

class ProxyFilterConfig(Base):
    """代理过滤配置"""
    __tablename__ = "np_proxy_filter_config"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, default=1, comment="用户ID")
    enable_whitelist = Column(Boolean, default=False, comment="是否启用白名单过滤")
    auto_save_enabled = Column(Boolean, default=False, comment="是否自动保存到数据库")
    max_memory_requests = Column(Integer, default=10000, comment="内存中最大请求数")
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "enable_whitelist": self.enable_whitelist,
            "auto_save_enabled": self.auto_save_enabled,
            "max_memory_requests": self.max_memory_requests,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }

