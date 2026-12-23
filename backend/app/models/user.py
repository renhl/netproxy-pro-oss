from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime, Boolean, ForeignKey, inspect, text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.models.database import Base

class User(Base):
    """用户模型"""
    __tablename__ = "np_users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True, comment="用户名")
    display_name = Column(String(100), comment="显示名称")
    email = Column(String(100), comment="邮箱")
    avatar_url = Column(String(255), comment="头像URL")
    is_active = Column(Integer, default=1, comment="是否激活：1-是，0-否")
    last_login_at = Column(DateTime, comment="最后登录时间")
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 关联关系
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="user", cascade="all, delete-orphan")
    proxy_config = relationship("UserProxyConfig", back_populates="user", cascade="all, delete-orphan", uselist=False)

class UserSession(Base):
    """用户会话模型"""
    __tablename__ = "np_user_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(BigInteger, ForeignKey("np_users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(255), nullable=False, index=True, comment="Token哈希值")
    refresh_token_hash = Column(String(255), comment="刷新Token哈希值")
    expires_at = Column(DateTime, nullable=False, comment="过期时间")
    refresh_expires_at = Column(DateTime, comment="刷新Token过期时间")
    is_active = Column(Integer, default=1, comment="是否有效：1-是，0-否")
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    
    # 关联关系
    user = relationship("User", back_populates="sessions")


def ensure_user_session_schema(bind) -> None:
    """Idempotently add user session columns that create_all will not add to existing installs."""
    inspector = inspect(bind)
    if not inspector.has_table(UserSession.__tablename__):
        return

    existing_columns = {column["name"] for column in inspector.get_columns(UserSession.__tablename__)}
    if "refresh_expires_at" in existing_columns:
        return

    ddl = (
        "ALTER TABLE np_user_sessions ADD COLUMN refresh_expires_at DATETIME NULL COMMENT '刷新Token过期时间'"
        if bind.dialect.name == "mysql"
        else "ALTER TABLE np_user_sessions ADD COLUMN refresh_expires_at DATETIME"
    )
    with bind.begin() as connection:
        connection.execute(text(ddl))
