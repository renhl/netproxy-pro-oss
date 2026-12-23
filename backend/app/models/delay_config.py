from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime, Float
from sqlalchemy.sql import func
from app.models.database import Base

class DelayConfig(Base):
    """网络延迟配置模型"""
    __tablename__ = "delay_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, comment="配置名称")
    description = Column(Text, comment="配置描述")
    
    # 全局延迟设置
    global_delay_enabled = Column(Boolean, default=False, comment="是否启用全局延迟")
    global_delay_ms = Column(Integer, default=0, comment="全局延迟毫秒数")
    
    # 域名特定延迟设置
    domain_delay_enabled = Column(Boolean, default=False, comment="是否启用域名特定延迟")
    domain_delay_config = Column(Text, comment="域名延迟配置JSON")
    
    # 随机延迟设置
    random_delay_enabled = Column(Boolean, default=False, comment="是否启用随机延迟")
    random_delay_min = Column(Integer, default=0, comment="随机延迟最小值(ms)")
    random_delay_max = Column(Integer, default=1000, comment="随机延迟最大值(ms)")
    
    # 状态
    is_enabled = Column(Boolean, default=True, comment="是否启用此配置")
    is_default = Column(Boolean, default=False, comment="是否为默认配置")
    
    # 时间戳
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "global_delay_enabled": self.global_delay_enabled,
            "global_delay_ms": self.global_delay_ms,
            "domain_delay_enabled": self.domain_delay_enabled,
            "domain_delay_config": self.domain_delay_config,
            "random_delay_enabled": self.random_delay_enabled,
            "random_delay_min": self.random_delay_min,
            "random_delay_max": self.random_delay_max,
            "is_enabled": self.is_enabled,
            "is_default": self.is_default,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
