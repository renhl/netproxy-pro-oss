from sqlalchemy import Column, BigInteger, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class UserProxyConfig(Base):
    __tablename__ = "np_user_proxy_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(BigInteger, ForeignKey("np_users.id", ondelete="CASCADE"), nullable=False, index=True)
    proxy_port = Column(Integer, nullable=False, unique=True, index=True, comment="代理端口")
    is_running = Column(Integer, default=0, comment="是否运行：1-是，0-否")
    last_started_at = Column(DateTime, comment="最后启动时间")
    last_stopped_at = Column(DateTime, comment="最后停止时间")
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 关系
    user = relationship("User", back_populates="proxy_config")
