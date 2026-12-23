from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from fastapi.security import HTTPAuthorizationCredentials
from app.models.database import get_db
from app.services.auth_service import auth_service
from app.middleware.auth_middleware import get_current_user, security
from app.models.user import User
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["认证"])

# 请求模型
class LoginRequest(BaseModel):
    username: str
    password: str

class RefreshTokenRequest(BaseModel):
    refresh_token: str

# 响应模型
class LoginResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None

class UserInfoResponse(BaseModel):
    id: int
    username: str
    display_name: Optional[str] = None
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    last_login_at: Optional[str] = None

@router.post("/login", response_model=LoginResponse)
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """
    用户登录
    """
    try:
        result = await auth_service.login(request.username, request.password, db)
        return result
    except Exception as e:
        logger.error(f"Login endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="登录服务异常"
        )

@router.post("/logout")
async def logout(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
):
    """
    用户登出
    """
    try:
        if credentials:
            auth_service.logout(credentials.credentials, db)
        return {
            "success": True,
            "message": "登出成功"
        }
    except Exception as e:
        logger.error(f"Logout endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="登出服务异常"
        )

@router.get("/me", response_model=UserInfoResponse)
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """
    获取当前用户信息
    """
    return UserInfoResponse(
        id=current_user.id,
        username=current_user.username,
        display_name=current_user.display_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        last_login_at=current_user.last_login_at.isoformat() if current_user.last_login_at else None
    )

@router.post("/refresh", response_model=LoginResponse)
async def refresh_token(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    """
    刷新token
    """
    try:
        return await auth_service.refresh_session(request.refresh_token, db)
    except Exception as e:
        logger.error(f"Refresh token endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token刷新服务异常"
        )

@router.get("/verify")
async def verify_token(current_user: User = Depends(get_current_user)):
    """
    验证token有效性
    """
    return {
        "success": True,
        "message": "Token有效",
        "user": {
            "id": current_user.id,
            "username": current_user.username,
            "display_name": current_user.display_name
        }
    }
