from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models.user import User
from app.services.proxy_service import proxy_service
from app.services.user_proxy_service import user_proxy_service
from app.config import settings
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter(prefix="/api/user-proxy", tags=["用户代理管理"])

class ProxyStatusResponse(BaseModel):
    success: bool
    message: str
    port: Optional[int] = None
    is_running: Optional[bool] = None
    last_started_at: Optional[str] = None
    last_stopped_at: Optional[str] = None

class AllProxyStatusResponse(BaseModel):
    user_id: int
    username: str
    display_name: str
    port: int
    is_running: bool
    last_started_at: Optional[str] = None
    last_stopped_at: Optional[str] = None

@router.post("/start", response_model=ProxyStatusResponse)
async def start_user_proxy(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """启动当前用户的代理服务"""
    if proxy_service.is_running:
        return ProxyStatusResponse(
            success=True,
            message="代理服务已在运行",
            port=settings.proxy_port,
            is_running=True
        )
    else:
        return ProxyStatusResponse(
            success=False,
            message="代理服务未运行，请联系管理员",
            port=settings.proxy_port,
            is_running=False
        )

@router.post("/stop", response_model=ProxyStatusResponse)
async def stop_user_proxy(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """停止当前用户的代理服务"""
    return ProxyStatusResponse(
        success=True,
        message="代理服务由系统管理，无法单独停止",
        port=settings.proxy_port,
        is_running=proxy_service.is_running
    )

@router.get("/status", response_model=ProxyStatusResponse)
async def get_user_proxy_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """获取当前用户的代理状态"""
    return ProxyStatusResponse(
        success=True,
        message="获取代理状态成功",
        port=settings.proxy_port,
        is_running=proxy_service.is_running
    )

@router.get("/all-status", response_model=List[AllProxyStatusResponse])
async def get_all_proxy_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """获取所有用户的代理状态（管理员功能）"""
    # 这里可以添加管理员权限检查
    # if not current_user.is_admin:
    #     raise HTTPException(status_code=403, detail="需要管理员权限")
    
    result = user_proxy_service.get_all_proxy_status(db)
    return [AllProxyStatusResponse(**item) for item in result]

@router.post("/check-conflicts")
async def check_port_conflicts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """检查并修复端口冲突（管理员功能）"""
    # 这里可以添加管理员权限检查
    # if not current_user.is_admin:
    #     raise HTTPException(status_code=403, detail="需要管理员权限")
    
    result = user_proxy_service.check_and_fix_port_conflicts(db)
    return result
