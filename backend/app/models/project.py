from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class Project(Base):
    __tablename__ = "np_projects"
    
    id = Column(BigInteger, primary_key=True, index=True)
    user_id = Column(BigInteger, ForeignKey("np_users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False, comment="项目名称")
    description = Column(Text, comment="项目描述")
    status = Column(Integer, default=1, comment="状态：1-启用，0-禁用")
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 关联关系
    user = relationship("User", back_populates="projects")
    api_interfaces = relationship("ApiInterface", back_populates="project", cascade="all, delete-orphan")
    api_collections = relationship("ApiCollection", back_populates="project", cascade="all, delete-orphan")


def allocate_project_id(db) -> int:
    """SQLite 下 BigInteger 主键不会自动自增，显式分配可兼容已有项目表。"""
    max_id = db.query(func.max(Project.id)).scalar()
    return int(max_id or 0) + 1
