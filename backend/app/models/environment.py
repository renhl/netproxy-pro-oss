from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.sql import func
from .database import Base

class Environment(Base):
    """
    环境配置表
    每个环境对应一条记录，可包含多个 Host 映射（类似 hosts 文件格式）
    """
    __tablename__ = "environments"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True, index=True, comment="环境名称")
    description = Column(String(500), nullable=True, comment="环境描述")
    
    # Host 映射配置（类似 hosts 文件格式）
    # 每行一个映射，格式：IP domain1 domain2 ...
    # 示例：
    # 192.0.2.10 api-health-test.example.test
    # 192.0.2.11 api-ms-test.example.org api-order-test.example.org
    host_mappings = Column(Text, nullable=True, comment="Host映射配置（类似hosts文件）")
    
    is_enabled = Column(Boolean, default=True, comment="是否启用")
    is_active = Column(Boolean, default=False, comment="是否为当前激活环境")
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    def __repr__(self):
        return f"<Environment(id={self.id}, name='{self.name}', is_active={self.is_active})>"

