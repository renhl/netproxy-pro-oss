from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class RegionConfig(Base):
    """地区配置模型"""
    __tablename__ = "region_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    ip_address = Column(String(45), nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "display_name": self.display_name,
            "ip_address": self.ip_address,
            "description": self.description,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }

class ProxyRegionSetting(Base):
    """代理地区设置模型"""
    __tablename__ = "proxy_region_settings"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, default=1)
    active_region_id = Column(Integer, ForeignKey("region_configs.id"))
    enable_region_switch = Column(Boolean, default=True)
    custom_headers = Column(Text)  # JSON 格式存储自定义 headers
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # 关联关系
    active_region = relationship("RegionConfig", foreign_keys=[active_region_id])
    
    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "active_region_id": self.active_region_id,
            "active_region": self.active_region.to_dict() if self.active_region else None,
            "enable_region_switch": self.enable_region_switch,
            "custom_headers": self.custom_headers,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
