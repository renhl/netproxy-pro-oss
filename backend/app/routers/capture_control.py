"""
抓包控制路由
"""
from fastapi import APIRouter, HTTPException
from app.services.proxy_service import proxy_service
from pydantic import BaseModel
from typing import Dict, Any

router = APIRouter(prefix="/api/capture", tags=["capture-control"])

class CaptureStatusResponse(BaseModel):
    success: bool
    message: str
    is_capturing: bool
    is_proxy_running: bool

@router.get("/status", response_model=CaptureStatusResponse)
async def get_capture_status():
    """获取抓包状态"""
    try:
        return CaptureStatusResponse(
            success=True,
            message="获取抓包状态成功",
            is_capturing=proxy_service.is_capturing,
            is_proxy_running=proxy_service.is_running
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取抓包状态失败: {str(e)}")

@router.post("/start", response_model=CaptureStatusResponse)
async def start_capture():
    """开始抓包"""
    try:
        if not proxy_service.is_running:
            return CaptureStatusResponse(
                success=False,
                message="代理服务未运行，无法开始抓包",
                is_capturing=False,
                is_proxy_running=False
            )
        
        proxy_service.start_capturing()
        return CaptureStatusResponse(
            success=True,
            message="抓包已开始",
            is_capturing=True,
            is_proxy_running=True
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"开始抓包失败: {str(e)}")

@router.post("/stop", response_model=CaptureStatusResponse)
async def stop_capture():
    """停止抓包"""
    try:
        proxy_service.stop_capturing()
        return CaptureStatusResponse(
            success=True,
            message="抓包已停止",
            is_capturing=False,
            is_proxy_running=proxy_service.is_running
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"停止抓包失败: {str(e)}")

@router.post("/toggle", response_model=CaptureStatusResponse)
async def toggle_capture():
    """切换抓包状态"""
    try:
        if not proxy_service.is_running:
            return CaptureStatusResponse(
                success=False,
                message="代理服务未运行，无法切换抓包状态",
                is_capturing=False,
                is_proxy_running=False
            )
        
        is_capturing = proxy_service.toggle_capturing()
        message = "抓包已开始" if is_capturing else "抓包已停止"
        
        return CaptureStatusResponse(
            success=True,
            message=message,
            is_capturing=is_capturing,
            is_proxy_running=True
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"切换抓包状态失败: {str(e)}")
