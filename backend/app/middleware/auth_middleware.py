from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.models.database import get_db
from app.services.auth_service import auth_service
from app.models.user import User
from typing import Optional
from datetime import datetime
import logging
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)

# HTTP Bearer 认证方案
security = HTTPBearer(auto_error=False)

LOCAL_DESKTOP_USERNAME = "local_desktop"
LOCAL_DESKTOP_DISPLAY_NAME = "本地桌面用户"


async def get_or_create_local_desktop_user(db: Session) -> User:
    """认证关闭时使用的本地桌面用户，避免依赖用户对象的旧接口返回 500。"""
    user = db.query(User).filter(User.username == LOCAL_DESKTOP_USERNAME).first()
    if user:
        if not user.is_active:
            user.is_active = 1
            db.commit()
            db.refresh(user)
        await auth_service._ensure_default_project(user.id, db)
        return user

    user = User(
        username=LOCAL_DESKTOP_USERNAME,
        display_name=LOCAL_DESKTOP_DISPLAY_NAME,
        email="local@netproxy.pro",
        avatar_url=None,
        is_active=1,
        last_login_at=datetime.now(),
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        user = db.query(User).filter(User.username == LOCAL_DESKTOP_USERNAME).first()
        if not user:
            raise

    await auth_service._ensure_default_project(user.id, db)
    return user


class AuthMiddleware:
    """认证中间件"""
    
    @staticmethod
    async def get_current_user(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
        db: Session = Depends(get_db)
    ):
        """
        获取当前用户 - 桌面应用已禁用登录，返回固定本地用户
        """
        return await get_or_create_local_desktop_user(db)
    
    @staticmethod
    async def get_current_user_optional(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
        db: Session = Depends(get_db)
    ):
        """
        获取当前用户（可选）
        如果token无效，返回None而不是抛出异常
        """
        if not credentials:
            return None
        
        user = auth_service.verify_token(credentials.credentials, db)
        if user and user.is_active:
            return user
        return None

# 创建依赖项
get_current_user = AuthMiddleware.get_current_user
get_current_user_optional = AuthMiddleware.get_current_user_optional
