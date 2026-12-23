from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from typing import Dict, Any
import json
import asyncio
import time
import logging
from app.services.websocket_manager import websocket_manager
from app.services.proxy_service import proxy_service
from app.services.request_cleanup_service import clear_captured_requests
from app.config import settings
from app.models.database import SessionLocal
from app.routers.proxy_config import ProxyConfig, reject_app_port_conflict

router = APIRouter()
logger = logging.getLogger(__name__)

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket连接端点"""
    client_info = {
        "ip": websocket.client.host if websocket.client else "unknown",
        "user_agent": websocket.headers.get("user-agent", "unknown")
    }

    await websocket_manager.connect(websocket, client_info)

    try:
        while True:
            # 接收客户端消息
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                websocket_manager.record_activity(websocket)
                await handle_client_message(websocket, message)
            except json.JSONDecodeError:
                await websocket_manager.send_personal_message({
                    "type": "error",
                    "message": "消息格式不是有效 JSON"
                }, websocket)
            except Exception as e:
                await websocket_manager.send_personal_message({
                    "type": "error",
                    "message": f"处理消息失败：{str(e)}"
                }, websocket)

    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket)
    except Exception as e:
        logger.warning("WebSocket connection error: %s", e)
        try:
            websocket_manager.disconnect(websocket)
        except Exception as disconnect_error:
            logger.debug("Ignoring WebSocket disconnect cleanup error: %s", disconnect_error)

async def handle_client_message(websocket: WebSocket, message: Dict[str, Any]):
    """处理客户端消息"""
    message_type = message.get("type")

    if message_type == "ping":
        # 响应ping消息
        await websocket_manager.send_personal_message({
            "type": "pong",
            "timestamp": time.time()
        }, websocket)

    elif message_type == "pong":
        # 处理 pong 响应，记录连接活跃
        websocket_manager.record_pong(websocket)

    elif message_type == "get_requests":
        # 获取请求列表，服务端做硬限制，避免 WebSocket 首屏大包卡死
        try:
            limit = int(message.get("limit", settings.proxy_live_request_limit))
        except (TypeError, ValueError):
            limit = settings.proxy_live_request_limit
        limit = max(1, min(limit, settings.proxy_live_request_limit_max))
        requests = proxy_service.get_requests(limit)
        await websocket_manager.send_personal_message({
            "type": "requests_list",
            "data": requests
        }, websocket)

    elif message_type == "clear_requests":
        # 清空请求列表
        db = SessionLocal()
        try:
            deleted_count = clear_captured_requests(db)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
        await websocket_manager.broadcast({
            "type": "requests_cleared",
            "message": "请求已清空",
            "deleted": deleted_count
        })

    elif message_type == "start_proxy":
        # 启动代理
        config = ProxyConfig(
            host=message.get("host", settings.proxy_host),
            port=message.get("port", settings.proxy_port),
        )
        reject_app_port_conflict(config.port)
        proxy_service.start_proxy(config.host, config.port)
        await websocket_manager.broadcast({
            "type": "proxy_status",
            "status": "started",
            "is_running": True,
            "host": config.host,
            "port": config.port
        })

    elif message_type == "stop_proxy":
        # 停止代理
        proxy_service.stop_proxy()
        await websocket_manager.broadcast({
            "type": "proxy_status",
            "status": "stopped",
            "is_running": False,
            "host": settings.proxy_host,
            "port": settings.proxy_port
        })

    elif message_type == "get_proxy_status":
        # 获取代理状态
        await websocket_manager.send_personal_message({
            "type": "proxy_status",
            "status": "running" if proxy_service.is_running else "stopped",
            "is_running": proxy_service.is_running,
            "host": settings.proxy_host,
            "port": settings.proxy_port,
            "requests_count": len(proxy_service.requests)
        }, websocket)

    else:
        # 未知消息类型
        await websocket_manager.send_personal_message({
            "type": "error",
            "message": f"未知消息类型：{message_type}"
        }, websocket)

@router.get("/ws/status")
async def get_websocket_status():
    """获取WebSocket连接状态"""
    return {
        "connection_count": websocket_manager.get_connection_count(),
        "connections": websocket_manager.get_connection_info()
    }
