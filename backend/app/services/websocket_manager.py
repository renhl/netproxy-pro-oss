import asyncio
import json
import time
import contextlib
from typing import List, Dict, Any, Optional
from fastapi import WebSocket, WebSocketDisconnect
import logging

logger = logging.getLogger(__name__)

class WebSocketManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.connection_data: Dict[WebSocket, Dict] = {}
        self._last_ping_time: Dict[WebSocket, float] = {}  # 记录上次 ping 时间
        self._last_pong_time: Dict[WebSocket, float] = {}  # 记录上次 pong 时间
        self._pending_pong: Dict[WebSocket, bool] = {}  # 是否等待 pong 响应
        self._send_locks: Dict[WebSocket, asyncio.Lock] = {}
        self._send_queues: Dict[WebSocket, asyncio.Queue[str]] = {}
        self._sender_tasks: Dict[WebSocket, asyncio.Task] = {}
        self._max_queue_size = 256
        self._send_timeout_seconds = 8

    async def connect(self, websocket: WebSocket, client_info: Dict = None):
        """接受WebSocket连接"""
        await websocket.accept()
        self.active_connections.append(websocket)
        now = time.time()
        self.connection_data[websocket] = client_info or {}
        self._last_ping_time[websocket] = now
        self._last_pong_time[websocket] = now
        self._pending_pong[websocket] = False
        self._send_locks[websocket] = asyncio.Lock()
        self._send_queues[websocket] = asyncio.Queue(maxsize=self._max_queue_size)
        self._sender_tasks[websocket] = asyncio.create_task(self._send_loop(websocket))
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        """断开WebSocket连接"""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        if websocket in self.connection_data:
            del self.connection_data[websocket]
        # 清理时间记录
        self._last_ping_time.pop(websocket, None)
        self._last_pong_time.pop(websocket, None)
        self._pending_pong.pop(websocket, None)
        self._send_locks.pop(websocket, None)
        self._send_queues.pop(websocket, None)
        task = self._sender_tasks.pop(websocket, None)
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()
        logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    def record_activity(self, websocket: WebSocket):
        """记录任意有效客户端消息，避免前端只发 ping 时被误判为 inactive。"""
        if websocket in self._last_pong_time:
            self._last_pong_time[websocket] = time.time()
            self._pending_pong[websocket] = False

    def record_pong(self, websocket: WebSocket):
        """记录 pong 响应"""
        self.record_activity(websocket)
        logger.debug(f"Pong received from {websocket.client.host if websocket.client else 'unknown'}")

    async def _send_text_locked(self, websocket: WebSocket, message: str):
        lock = self._send_locks.setdefault(websocket, asyncio.Lock())
        async with lock:
            await asyncio.wait_for(websocket.send_text(message), timeout=self._send_timeout_seconds)

    async def _send_loop(self, websocket: WebSocket):
        queue = self._send_queues[websocket]
        try:
            while websocket in self.active_connections:
                message = await queue.get()
                try:
                    await self._send_text_locked(websocket, message)
                except Exception as e:
                    logger.warning(f"Queued WebSocket send failed: {e}")
                    self.disconnect(websocket)
                    return
                finally:
                    with contextlib.suppress(ValueError):
                        queue.task_done()
        except asyncio.CancelledError:
            return

    def _enqueue_text(self, websocket: WebSocket, message: str) -> bool:
        queue = self._send_queues.get(websocket)
        if not queue:
            return False
        if queue.full():
            try:
                queue.get_nowait()
                with contextlib.suppress(ValueError):
                    queue.task_done()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(message)
            return True
        except asyncio.QueueFull:
            return False

    def _broadcast_serialized_nowait(self, message: Dict[str, Any]):
        if not self.active_connections:
            return
        try:
            message_str = self._serialize_message(message)
        except Exception as e:
            logger.warning(f"Error serializing broadcast: {e}")
            return
        for connection in list(self.active_connections):
            if not self._enqueue_text(connection, message_str):
                self.disconnect(connection)

    def broadcast_threadsafe(self, message: Dict[str, Any], loop: asyncio.AbstractEventLoop):
        """从非事件循环线程投递广播，避免为高频抓包创建大量等待发送的 coroutine。"""
        if not loop or not loop.is_running():
            return
        loop.call_soon_threadsafe(self._broadcast_serialized_nowait, message)

    async def send_personal_message(self, message: Dict[str, Any], websocket: WebSocket):
        """发送个人消息"""
        try:
            message_str = self._serialize_message(message)
            await self._send_text_locked(websocket, message_str)
        except Exception as e:
            logger.warning(f"Error sending personal message: {e}")
            self.disconnect(websocket)

    async def broadcast(self, message: Dict[str, Any]):
        """广播消息给所有连接的客户端"""
        if not self.active_connections:
            return

        self._broadcast_serialized_nowait(message)

    async def broadcast_to_type(self, message: Dict[str, Any], message_type: str):
        """广播特定类型的消息"""
        message["type"] = message_type
        await self.broadcast(message)

    def get_connection_count(self) -> int:
        """获取连接数量"""
        return len(self.active_connections)

    def get_connection_info(self) -> List[Dict]:
        """获取连接信息"""
        return [
            {
                "websocket": str(ws),
                "info": info,
                "last_ping": self._last_ping_time.get(ws, 0),
                "last_pong": self._last_pong_time.get(ws, 0),
                "pending_pong": self._pending_pong.get(ws, False)
            }
            for ws, info in self.connection_data.items()
        ]

    async def ping_all(self):
        """向所有连接发送ping消息，并检查超时连接"""
        now = time.time()
        disconnected = []

        for connection in list(self.active_connections):
            # 检查是否超时（等待 pong 超过 60 秒）
            if self._pending_pong.get(connection, False):
                last_ping = self._last_ping_time.get(connection, 0)
                if now - last_ping > 60:
                    logger.warning(f"WebSocket timeout (no pong for 60s), disconnecting")
                    disconnected.append(connection)
                    continue

            # 检查是否完全没有活动超过 90 秒
            last_pong = self._last_pong_time.get(connection, 0)
            if now - last_pong > 90:
                logger.warning(f"WebSocket inactive (no pong for 90s), disconnecting")
                disconnected.append(connection)
                continue

            # 发送 ping
            try:
                message_str = json.dumps({
                    "type": "ping",
                    "timestamp": now
                }, ensure_ascii=False)
                await self._send_text_locked(connection, message_str)
                self._last_ping_time[connection] = now
                self._pending_pong[connection] = True
            except Exception as e:
                logger.warning(f"Failed to send ping: {e}")
                disconnected.append(connection)

        # 清理超时连接
        for conn in disconnected:
            self.disconnect(conn)

        logger.debug(f"Ping sent to {len(self.active_connections)} connections, {len(disconnected)} timed out")

    def _sanitize_for_json(self, value: Any) -> Any:
        """替换孤立 surrogate，避免 WebSocket send_text UTF-8 编码失败。"""
        if isinstance(value, str):
            return value.encode("utf-8", errors="replace").decode("utf-8", errors="replace")
        if isinstance(value, list):
            return [self._sanitize_for_json(item) for item in value]
        if isinstance(value, tuple):
            return [self._sanitize_for_json(item) for item in value]
        if isinstance(value, dict):
            return {
                self._sanitize_for_json(key): self._sanitize_for_json(item)
                for key, item in value.items()
            }
        return value

    def _serialize_message(self, message: Dict[str, Any]) -> str:
        """优先走快速 JSON 序列化，仅在发现坏 Unicode 时递归清洗。"""
        message_str = json.dumps(message, ensure_ascii=False, default=str)
        try:
            message_str.encode("utf-8")
            return message_str
        except UnicodeEncodeError:
            return json.dumps(self._sanitize_for_json(message), ensure_ascii=False, default=str)

    async def send_system_message(self, message: str, level: str = "info"):
        """发送系统消息"""
        await self.broadcast({
            "type": "system_message",
            "message": message,
            "level": level,
            "timestamp": time.time()
        })

# 全局WebSocket管理器实例
websocket_manager = WebSocketManager()
