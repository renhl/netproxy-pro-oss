import asyncio
import json
import time
import os
import random
import fnmatch
import logging
import re
import socket
import threading
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
from mitmproxy import http, tls
from mitmproxy.tools.dump import DumpMaster
from mitmproxy.options import Options
from app.models.database import SessionLocal
from app.models.request import REQUEST_EXTRA_FIELDS, Request
from app.models.mock_rule import MockRule
from app.models.region_config import RegionConfig, ProxyRegionSetting

# 配置日志
logger = logging.getLogger(__name__)
from app.models.delay_config import DelayConfig
from app.models.domain_whitelist import DomainWhitelist, ProxyFilterConfig
from app.services.websocket_manager import websocket_manager
from app.utils.cert_manager import cert_manager
from app.config import settings

# 主事件循环引用（由 startup_event 注入）
# 用于从 mitmproxy 线程安全地向 WebSocket 推送消息
_main_event_loop: Optional[asyncio.AbstractEventLoop] = None


def set_main_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    """由 FastAPI startup_event 调用，记录 uvicorn 主事件循环"""
    global _main_event_loop
    _main_event_loop = loop
    logger.info("[WebSocket] 主事件循环已注册，跨线程广播已就绪")


def get_main_event_loop() -> Optional[asyncio.AbstractEventLoop]:
    """Return the FastAPI event loop for services that need thread-safe scheduling."""
    return _main_event_loop

class ProxyService:
    def __init__(self):
        self.requests: List[Dict] = []
        self.request_index: Dict[str, Dict] = {}
        self.request_db_ids: Dict[str, int] = {}
        self.live_payload_cache: Dict[str, Dict] = {}
        self.image_previews: Dict[str, Dict] = {}
        self.image_preview_order: List[str] = []
        self.image_preview_total_bytes = 0
        self.max_requests = settings.proxy_max_requests
        self.master: Optional[DumpMaster] = None
        self.proxy_thread = None
        self.proxy_loop: Optional[asyncio.AbstractEventLoop] = None
        self.listen_host: Optional[str] = None
        self.listen_port: Optional[int] = None
        self.is_running = False
        self.is_capturing = True  # 新增：控制是否抓包
        # 缓存地区配置，避免每次请求都查询数据库
        self._region_cache = None
        self._region_cache_time = 0
        self._cache_timeout = 60  # 缓存60秒

        # 缓存延迟配置
        self._delay_cache = None
        self._delay_cache_time = 0

        # 缓存域名白名单和过滤配置
        self._whitelist_cache = None
        self._whitelist_cache_time = 0
        self._filter_config_cache = None
        self._filter_config_cache_time = 0

        # 缓存 Host 映射配置
        self._host_mapping_cache = None
        self._host_mapping_cache_time = 0

        # mitmproxy 的 HTTP flow 在某些场景下不会携带完整连接时间戳。
        # 这里用连接 hook 记录轻量兜底数据，详情页能展示真实可获取的连接/TLS 阶段。
        self._connection_timing_cache: Dict[str, Dict[str, float]] = {}
        self._connection_timing_order: List[str] = []
        self._connection_timing_lock = threading.Lock()
        self._connection_timing_max = 2048

    @staticmethod
    def _flow_host(flow: http.HTTPFlow) -> str:
        """获取不含端口的主机名，便于白名单、延迟和 Host 映射稳定匹配。"""
        parsed_url = urlparse(flow.request.pretty_url)
        return parsed_url.hostname or parsed_url.netloc

    @staticmethod
    def _message_content_bytes(message) -> bytes:
        """读取消息正文，遇到错误的 Content-Encoding 时退回原始字节。"""
        try:
            content = message.get_content(strict=False)
        except Exception:
            content = getattr(message, "raw_content", None)
        if content is None:
            return b""
        if isinstance(content, str):
            return content.encode("utf-8", errors="replace")
        return bytes(content)

    @staticmethod
    def _safe_message_text(message) -> str:
        return ProxyService._safe_message_text_with_truncation(message)[0]

    @staticmethod
    def _safe_message_text_with_truncation(message) -> tuple[str, bool]:
        """安全读取请求/响应文本，遇到二进制、坏编码或错误压缩头时不让代理钩子失败。"""
        content = ProxyService._message_content_bytes(message)
        if not content:
            return "", False

        max_body_size = max(0, int(getattr(settings, "proxy_max_body_capture_size", 512 * 1024)))
        if max_body_size and len(content) > max_body_size:
            preview = bytes(content[:max_body_size])
            try:
                preview_text = preview.decode("utf-8", errors="replace")
            except Exception:
                preview_text = f"[二进制内容预览已省略：{max_body_size} bytes]"
            return (
                f"{preview_text}\n\n"
                f"[已截断：仅抓取前 {max_body_size} / {len(content)} bytes]"
            ), True

        try:
            return ProxyService._sanitize_text(message.get_text(strict=False) or ""), False
        except TypeError:
            try:
                return ProxyService._sanitize_text(message.get_text() or ""), False
            except Exception:
                return ProxyService._sanitize_text(content.decode("utf-8", errors="replace")), False
        except Exception:
            return ProxyService._sanitize_text(content.decode("utf-8", errors="replace")), False

    @staticmethod
    def _sanitize_text(value: str) -> str:
        return value.encode("utf-8", errors="replace").decode("utf-8", errors="replace")

    @staticmethod
    def _media_type_from_headers(headers) -> str:
        content_type = ProxyService._header_value(headers, "Content-Type")
        return str(content_type or "").split(";", 1)[0].strip().lower()

    @staticmethod
    def _is_text_like_media_type(media_type: str) -> bool:
        if not media_type:
            return False
        if media_type.startswith("text/"):
            return True
        if media_type in {
            "application/json",
            "application/javascript",
            "application/x-javascript",
            "application/xml",
            "application/xhtml+xml",
            "application/x-www-form-urlencoded",
            "application/graphql",
            "application/problem+json",
        }:
            return True
        return media_type.endswith("+json") or media_type.endswith("+xml")

    @staticmethod
    def _looks_like_binary_content(content: bytes) -> bool:
        if not content:
            return False
        sample = content[:2048]
        if b"\x00" in sample:
            return True
        control_bytes = sum(1 for byte in sample if byte < 32 and byte not in (9, 10, 13))
        return control_bytes / max(1, len(sample)) > 0.10

    def _binary_response_payload(self, message, request_id: str) -> Optional[Dict]:
        media_type = self._media_type_from_headers(getattr(message, "headers", None))
        if media_type.startswith("image/") or self._is_text_like_media_type(media_type):
            return None

        content = self._message_content_bytes(message)
        if not media_type and not self._looks_like_binary_content(content):
            return None

        label = media_type or "application/octet-stream"
        return {
            "response_body": f"[二进制响应：{label}, {len(content)} bytes]",
            "response_body_kind": "binary",
            "response_content_type": label,
            "response_body_size": len(content),
            "response_body_available": True,
            "__response_body_bytes": content,
        }

    def _request_body_payload(self, message) -> Dict:
        media_type = self._media_type_from_headers(getattr(message, "headers", None))
        content = self._message_content_bytes(message)
        if not self._is_text_like_media_type(media_type):
            if media_type or self._looks_like_binary_content(content):
                label = media_type or "application/octet-stream"
                return {
                    "request_body": f"[二进制请求：{label}, {len(content)} bytes]",
                    "request_body_kind": "binary",
                    "request_content_type": label,
                    "request_body_size": len(content),
                    "request_body_available": True,
                    "__request_body_bytes": content,
                }

        request_text, truncated = self._safe_message_text_with_truncation(message)
        return {
            "request_body": request_text,
            "request_body_kind": "text" if content else "",
            "request_content_type": media_type,
            "request_body_size": len(content),
            "request_body_truncated": truncated,
            "request_body_available": False,
        }

    @staticmethod
    def _truncate_live_text(value: Optional[str]) -> tuple[str, bool]:
        text = value or ""
        max_size = max(0, int(getattr(settings, "proxy_live_body_preview_size", 64 * 1024)))
        if max_size and len(text) > max_size:
            return (
                f"{text[:max_size]}\n\n[实时预览已截断：仅显示前 {max_size} / {len(text)} 字符]",
                True,
            )
        return text, False

    def _live_payload(self, data: Dict) -> Dict:
        """给 WebSocket/实时列表返回轻量副本，避免大正文撑爆前端和消息队列。"""
        payload = {key: value for key, value in data.items() if not str(key).startswith("__")}
        for field in ("request_body", "response_body"):
            if field in payload and payload[field]:
                payload[field], truncated = self._truncate_live_text(str(payload[field]))
                if truncated:
                    payload[f"{field}_truncated"] = True
        return payload

    def get_full_live_payload(self, data: Dict) -> Dict:
        """给详情页返回完整实时请求副本，不复用列表的截断缓存。"""
        payload = {key: value for key, value in data.items() if not str(key).startswith("__")}
        payload["request_body_truncated"] = bool(payload.get("request_body_truncated", False))
        payload["response_body_truncated"] = bool(payload.get("response_body_truncated", False))
        return payload

    def _get_cached_live_payload(self, data: Dict) -> Dict:
        request_id = str(data.get("id") or "")
        if not request_id:
            return self._live_payload(data)

        cached = self.live_payload_cache.get(request_id)
        if cached is not None:
            return cached

        payload = self._live_payload(data)
        self.live_payload_cache[request_id] = payload
        return payload

    def _invalidate_live_payload(self, request_id: str) -> None:
        self.live_payload_cache.pop(str(request_id), None)

    def _schedule_broadcast(self, payload: Dict) -> None:
        """从 mitmproxy 线程安全地把消息投递到 FastAPI 主事件循环。"""
        if _main_event_loop is None or not _main_event_loop.is_running():
            return
        try:
            websocket_manager.broadcast_threadsafe(payload, _main_event_loop)
        except Exception as e:
            logger.warning(f"[WebSocket] 广播失败: {e}")

    @staticmethod
    def _assert_port_available(host: str, port: int) -> None:
        """在启动 mitmproxy 前主动发现端口冲突，避免 API 返回假成功。"""
        bind_host = "127.0.0.1" if host == "localhost" else host
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((bind_host, port))

    def _wait_until_listening(self, host: str, port: int, timeout: float = 5.0) -> None:
        """等待 mitmproxy 后台线程完成监听，避免 API 返回假成功。"""
        probe_host = "127.0.0.1" if host in {"0.0.0.0", "::", "localhost"} else host
        deadline = time.time() + timeout
        last_error: Optional[Exception] = None

        while time.time() < deadline:
            if self.proxy_thread and not self.proxy_thread.is_alive() and not self.is_running:
                break
            try:
                with socket.create_connection((probe_host, port), timeout=0.25):
                    return
            except OSError as error:
                last_error = error
                time.sleep(0.1)

        self.is_running = False
        if self.master:
            try:
                self._shutdown_master(self.master)
            except Exception:
                pass
        raise RuntimeError(f"代理端口 {port} 未能在 {timeout:.0f} 秒内监听: {last_error}")

    @staticmethod
    def _header_value(headers, name: str) -> str:
        if not headers:
            return ""
        try:
            return str(headers.get(name, "") or headers.get(name.lower(), "") or headers.get(name.title(), ""))
        except Exception:
            return ""

    @staticmethod
    def _extra_payload(data: Dict) -> Dict:
        return {
            field: data[field]
            for field in REQUEST_EXTRA_FIELDS
            if field in data and data[field] is not None
        }

    @staticmethod
    def _nested_source_value(source: Dict, field_name: str):
        if "." not in field_name:
            return None

        current = source
        for segment in field_name.split("."):
            if not isinstance(current, dict) or segment not in current:
                return None
            current = current.get(segment)
        return current

    @staticmethod
    def _source_value(source, field_name: str):
        if not source:
            return None
        if isinstance(source, dict):
            value = source.get(field_name)
            if value is not None:
                return value
            return ProxyService._nested_source_value(source, field_name)

        value = getattr(source, field_name, None)
        if value is not None:
            return value

        get_state = getattr(source, "get_state", None)
        if callable(get_state):
            try:
                state = get_state()
            except Exception:
                state = None
            if isinstance(state, dict):
                value = state.get(field_name)
                if value is not None:
                    return value
                return ProxyService._nested_source_value(state, field_name)
        return None

    @staticmethod
    def _timestamp_value(source, *field_names: str) -> Optional[float]:
        if not source:
            return None
        for field_name in field_names:
            value = ProxyService._source_value(source, field_name)
            if isinstance(value, (int, float)) and value >= 0:
                return float(value)
            if isinstance(value, str):
                try:
                    numeric_value = float(value)
                except ValueError:
                    continue
                if numeric_value >= 0:
                    return numeric_value
        return None

    @staticmethod
    def _duration_ms(start: Optional[float], end: Optional[float]) -> Optional[int]:
        if start is None or end is None or end < start:
            return None
        return max(0, int(round((end - start) * 1000)))

    @staticmethod
    def _first_timestamp(*values: Optional[float]) -> Optional[float]:
        for value in values:
            if value is not None:
                return value
        return None

    @staticmethod
    def _format_address(address) -> str:
        if not address:
            return ""
        if isinstance(address, (list, tuple)):
            if len(address) >= 2:
                return f"{address[0]}:{address[1]}"
            if len(address) == 1:
                return str(address[0])
        return str(address)

    def _connection_timing_key(self, conn) -> str:
        if not conn:
            return ""

        conn_id = self._source_value(conn, "id")
        if conn_id:
            return str(conn_id)

        address = (
            self._source_value(conn, "peername")
            or self._source_value(conn, "address")
            or self._source_value(conn, "ip_address")
        )
        address_text = self._format_address(address)
        return address_text

    def _remember_connection_timing(self, conn, **fields: float) -> None:
        key = self._connection_timing_key(conn)
        if not key:
            return

        values = {
            field: float(value)
            for field, value in fields.items()
            if isinstance(value, (int, float)) and value >= 0
        }
        if not values:
            return

        with self._connection_timing_lock:
            existing = self._connection_timing_cache.get(key)
            if existing is None:
                existing = {}
                self._connection_timing_cache[key] = existing
                self._connection_timing_order.append(key)
            existing.update(values)

            overflow = len(self._connection_timing_order) - self._connection_timing_max
            if overflow > 0:
                for old_key in self._connection_timing_order[:overflow]:
                    self._connection_timing_cache.pop(old_key, None)
                self._connection_timing_order = self._connection_timing_order[overflow:]

    def _cached_connection_timing(self, conn) -> Dict[str, float]:
        key = self._connection_timing_key(conn)
        if not key:
            return {}
        with self._connection_timing_lock:
            return dict(self._connection_timing_cache.get(key) or {})

    @staticmethod
    def _timestamp_from_cache(cache: Dict[str, Any], *field_names: str) -> Optional[float]:
        for field_name in field_names:
            value = cache.get(field_name)
            if isinstance(value, (int, float)) and value >= 0:
                return float(value)
            if isinstance(value, str):
                try:
                    numeric_value = float(value)
                except ValueError:
                    continue
                if numeric_value >= 0:
                    return numeric_value
        return None

    def server_connected(self, data) -> None:
        """mitmproxy hook：上游 TCP 连接完成。"""
        server = getattr(data, "server", None)
        self._remember_connection_timing(server, server_tcp_setup_timestamp=time.time())

    def server_connect_error(self, data) -> None:
        """mitmproxy hook：连接失败时也保留开始时间，便于失败详情展示。"""
        server = getattr(data, "server", None)
        self._remember_connection_timing(server, server_connect_error_timestamp=time.time())

    @staticmethod
    def _decode_connection_value(value) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return str(value)

    @staticmethod
    def _ip_address_text(value) -> str:
        if value is None:
            return ""
        try:
            import ipaddress
            ipaddress.ip_address(str(value))
            return str(value)
        except ValueError:
            return ""

    def _flow_connection_payload(self, flow: http.HTTPFlow) -> Dict:
        client_conn = getattr(flow, "client_conn", None)
        server_conn = getattr(flow, "server_conn", None)
        server_address = self._source_value(server_conn, "address")
        peer_address = (
            self._source_value(server_conn, "peername")
            or self._source_value(server_conn, "ip_address")
        )
        source_address = (
            self._source_value(server_conn, "sockname")
            or self._source_value(server_conn, "source_address")
        )
        client_address = self._source_value(client_conn, "address")
        client_ip = ""
        if isinstance(client_address, (list, tuple)) and client_address:
            client_ip = str(client_address[0])

        resolved_ip = ""
        if isinstance(peer_address, (list, tuple)) and peer_address:
            resolved_ip = self._ip_address_text(peer_address[0])
        elif isinstance(server_address, (list, tuple)) and server_address:
            resolved_ip = self._ip_address_text(server_address[0])

        tls_established = bool(self._source_value(server_conn, "tls_established"))
        tls_version = self._decode_connection_value(self._source_value(server_conn, "tls_version"))
        cipher_suite = self._decode_connection_value(
            self._source_value(server_conn, "cipher_suite")
            or self._source_value(server_conn, "cipher")
        )
        alpn = self._decode_connection_value(self._source_value(server_conn, "alpn"))
        sni = self._decode_connection_value(
            self._source_value(server_conn, "sni")
            or self._source_value(server_conn, "server_name")
        )

        payload = {
            "resolved_ip": resolved_ip,
            "server_ip": resolved_ip,
            "remote_ip": resolved_ip,
            "client_ip": client_ip,
            "client_address": self._format_address(client_address),
            "client_addr": self._format_address(client_address),
            "server_address": self._format_address(server_address),
            "remote_address": self._format_address(peer_address or server_address),
            "upstream_address": self._format_address(peer_address or server_address),
            "source_address": self._format_address(source_address),
            "tls_established": tls_established if tls_established else None,
            "tls_version": tls_version,
            "cipher_suite": cipher_suite,
            "alpn": alpn,
            "sni": sni,
        }
        return {key: value for key, value in payload.items() if value not in (None, "")}

    def _flow_timing_payload(self, flow: http.HTTPFlow) -> Dict:
        request_start = self._timestamp_value(
            flow.request,
            "timestamp_start",
            "request_start_timestamp",
            "request_started_at",
            "start_time",
            "started_at",
            "timing.requestStart",
            "timing.request_start",
            "timings.requestStart",
            "timings.request_start",
            "time_info.requestStart",
            "time_info.request_start",
        )
        request_end = self._timestamp_value(
            flow.request,
            "timestamp_end",
            "request_end_timestamp",
            "request_completed_at",
            "end_time",
            "completed_at",
            "timing.requestEnd",
            "timing.request_end",
            "timings.requestEnd",
            "timings.request_end",
            "time_info.requestEnd",
            "time_info.request_end",
        )
        response = getattr(flow, "response", None)
        response_start = self._timestamp_value(
            response,
            "timestamp_start",
            "response_start_timestamp",
            "response_started_at",
            "start_time",
            "started_at",
            "timing.responseStart",
            "timing.response_start",
            "timings.responseStart",
            "timings.response_start",
            "time_info.responseStart",
            "time_info.response_start",
        )
        response_end = self._timestamp_value(
            response,
            "timestamp_end",
            "response_end_timestamp",
            "response_completed_at",
            "end_time",
            "completed_at",
            "timing.responseEnd",
            "timing.response_end",
            "timings.responseEnd",
            "timings.response_end",
            "time_info.responseEnd",
            "time_info.response_end",
        )

        server_conn = getattr(flow, "server_conn", None)
        server_timing_cache = self._cached_connection_timing(server_conn)
        server_start = self._first_timestamp(
            self._timestamp_value(
                server_conn,
                "timestamp_start",
                "server_start_timestamp",
                "connection_start_timestamp",
                "connect_start_timestamp",
                "timestamp_connect_start",
                "start_time",
                "timing.serverStart",
                "timing.connectStart",
                "timings.serverStart",
                "timings.connectStart",
                "time_info.serverStart",
                "time_info.connect_start",
            ),
            self._timestamp_from_cache(server_timing_cache, "server_start_timestamp", "connect_start_timestamp"),
        )
        dns_start = self._timestamp_value(
            server_conn,
            "timestamp_dns_start",
            "dns_start_timestamp",
            "dns_start",
            "timing.dnsStart",
            "timings.dnsStart",
            "time_info.dnsStart",
            "time_info.dns_start",
        )
        dns_end = self._timestamp_value(
            server_conn,
            "timestamp_dns_end",
            "dns_end_timestamp",
            "dns_end",
            "timing.dnsEnd",
            "timings.dnsEnd",
            "time_info.dnsEnd",
            "time_info.dns_end",
        )
        tcp_setup = self._first_timestamp(
            self._timestamp_value(
                server_conn,
                "timestamp_tcp_setup",
                "server_tcp_setup_timestamp",
                "connection_established_timestamp",
                "connect_end_timestamp",
                "timestamp_connect_end",
                "tcp_setup_timestamp",
                "connect_end",
                "timing.tcpSetup",
                "timing.connectEnd",
                "timings.tcpSetup",
                "timings.connectEnd",
                "time_info.tcpSetup",
                "time_info.connect_end",
            ),
            self._timestamp_from_cache(server_timing_cache, "server_tcp_setup_timestamp", "connect_end_timestamp"),
        )
        tls_setup = self._first_timestamp(
            self._timestamp_value(
                server_conn,
                "timestamp_tls_setup",
                "server_tls_setup_timestamp",
                "tls_setup_timestamp",
                "ssl_setup_timestamp",
                "tls_established_timestamp",
                "timestamp_ssl_setup",
                "timing.tlsSetup",
                "timing.sslSetup",
                "timings.tlsSetup",
                "timings.sslSetup",
                "time_info.tlsSetup",
                "time_info.tls_end",
            ),
            self._timestamp_from_cache(server_timing_cache, "server_tls_setup_timestamp", "tls_setup_timestamp"),
        )

        self._remember_connection_timing(
            server_conn,
            **{
                key: value
                for key, value in {
                    "server_start_timestamp": server_start,
                    "server_tcp_setup_timestamp": tcp_setup,
                    "server_tls_setup_timestamp": tls_setup,
                }.items()
                if value is not None
            },
        )

        dns_ms = self._duration_ms(dns_start, dns_end)
        connect_ms = self._duration_ms(self._first_timestamp(dns_end, server_start), tcp_setup)
        tls_ms = self._duration_ms(self._first_timestamp(tcp_setup, server_start), tls_setup)
        request_ms = self._duration_ms(request_start, request_end)
        wait_start = self._first_timestamp(request_end, request_start)
        wait_end = self._first_timestamp(response_start, response_end)
        wait_ms = self._duration_ms(wait_start, wait_end)
        response_ms = self._duration_ms(response_start, response_end)

        timings = {
            key: value
            for key, value in {
                "dns": dns_ms,
                "connect": connect_ms,
                "ssl": tls_ms,
                "send": request_ms,
                "wait": wait_ms,
                "receive": response_ms,
            }.items()
            if value is not None
        }

        payload = {
            "request_start_timestamp": request_start,
            "request_end_timestamp": request_end,
            "response_start_timestamp": response_start,
            "response_end_timestamp": response_end,
            "server_start_timestamp": server_start,
            "server_tcp_setup_timestamp": tcp_setup,
            "server_tls_setup_timestamp": tls_setup,
            "dns_start_timestamp": dns_start,
            "dns_end_timestamp": dns_end,
            "dns_ms": dns_ms,
            "connect_ms": connect_ms,
            "tls_ms": tls_ms,
            "request_ms": request_ms,
            "wait_ms": wait_ms,
            "response_ms": response_ms,
            "timings": timings or None,
        }
        return {key: value for key, value in payload.items() if value is not None}

    def _store_image_preview(self, request_id: str, content: bytes, media_type: str) -> str:
        key = str(request_id)
        existing = self.image_previews.pop(key, None)
        if existing:
            self.image_preview_total_bytes -= int(existing.get("size", 0))
            self.image_preview_order = [item for item in self.image_preview_order if item != key]

        self.image_previews[key] = {
            "content": bytes(content),
            "media_type": media_type,
            "size": len(content),
            "created_at": time.time(),
        }
        self.image_preview_order.append(key)
        self.image_preview_total_bytes += len(content)

        max_items = int(getattr(settings, "proxy_image_preview_cache_items", 128))
        max_bytes = int(getattr(settings, "proxy_image_preview_cache_size", 16 * 1024 * 1024))
        while self.image_preview_order and (
            len(self.image_preview_order) > max_items or self.image_preview_total_bytes > max_bytes
        ):
            old_key = self.image_preview_order.pop(0)
            old = self.image_previews.pop(old_key, None)
            if old:
                self.image_preview_total_bytes -= int(old.get("size", 0))

        return f"/api/requests/live/{key}/image-preview"

    def get_image_preview(self, request_id: str) -> Optional[Dict]:
        return self.image_previews.get(str(request_id))

    def _image_preview_payload(self, message, request_id: str) -> Dict:
        """为图片响应生成受限预览字段，非图片不改变原有数据结构。"""
        content_type = self._header_value(getattr(message, "headers", None), "Content-Type")
        media_type = content_type.split(";", 1)[0].strip().lower()
        if not media_type.startswith("image/"):
            return {}

        content = self._message_content_bytes(message)
        content_size = len(content)
        max_preview_size = max(0, int(getattr(settings, "proxy_image_preview_max_size", 1024 * 1024)))
        payload = {
            "response_body_kind": "image",
            "response_content_type": media_type,
            "response_body_size": content_size,
            "response_body_available": True,
            "__response_body_bytes": content,
        }

        if not content:
            payload.update({
                "response_image_preview_skipped": True,
                "response_image_preview_reason": "图片响应内容为空",
            })
            return payload

        if max_preview_size and content_size > max_preview_size:
            payload.update({
                "response_image_preview_skipped": True,
                "response_image_preview_reason": f"图片大小 {content_size} bytes 超过预览上限 {max_preview_size} bytes",
            })
            return payload

        payload["response_image_preview_url"] = self._store_image_preview(request_id, bytes(content), media_type)
        return payload

    def request(self, flow: http.HTTPFlow) -> None:
        """处理请求"""
        try:
            # 检查是否启用抓包
            if not self.is_capturing:
                # 如果抓包已关闭，直接放行，不记录
                return

            # 解析URL
            parsed_url = urlparse(flow.request.pretty_url)
            domain = self._flow_host(flow)
            path = parsed_url.path or "/"

            # 检查域名白名单过滤
            if not self._should_process_request(domain):
                # 不在白名单中，直接放行，不记录
                return

            # 应用网络延迟（在请求发送前）
            self._apply_network_delay(flow)

            # 应用 Host 映射（HTTP 请求）
            # 注意：HTTPS 的映射在 tls_clienthello 中处理
            try:
                self._apply_host_mapping(flow, domain)
            except Exception as e:
                # Host 映射出错不影响正常请求
                logger.warning(f"Host mapping error (ignored): {e}")

            # 应用地区配置和自定义headers（可以通过环境变量控制）
            try:
                self._apply_region_headers(flow)
            except Exception as e:
                # 如果地区配置出错，不影响正常的请求处理
                logger.warning(f"Region headers error (ignored): {e}")

            # 检查是否有 Mock 规则匹配。
            mock_rule = self._check_mock_rules(flow.request.method, flow.request.pretty_url)
            if mock_rule:
                mock_type = mock_rule.get("mock_type", "response")
                logger.info(f"[Mock] Mock 类型: {mock_type}")

                # 根据 mock_type 决定如何处理
                if mock_type == "request":
                    # 【仅修改请求】：修改请求头/请求体，忽略响应体配置，发送真实请求
                    logger.info(f"[Mock] 模式：仅修改请求")
                    if not self._apply_mock_request_mutations(flow, mock_rule):
                        logger.warning(f"[Mock] 未配置请求头或请求体，请求不会被修改")
                    logger.info(f"[Mock] 请求已修改，继续发送到真实服务器")
                    # 不设置 flow.mock_rule，避免任何副作用

                elif mock_type == "response":
                    # 【仅返回响应】：不修改请求，直接返回 Mock 响应。
                    logger.info(f"[Mock] 模式：仅返回响应")
                    logger.info(f"[Mock] 不修改请求体，保持原始请求")
                    self._record_request_data(flow, domain, path)
                    self._apply_mock_response(flow, mock_rule)
                    return  # 不发送真实请求

                elif mock_type == "both":
                    # 【请求 + 响应】：修改请求头/请求体，然后返回 Mock 响应（不发送真实请求）。
                    logger.info(f"[Mock] 模式：请求 + 响应")
                    if not self._apply_mock_request_mutations(flow, mock_rule):
                        logger.warning(f"[Mock] 未配置请求头或请求体，请求不会被修改")

                    self._record_request_data(flow, domain, path)
                    self._apply_mock_response(flow, mock_rule)
                    return  # 不发送真实请求

            # 记录请求数据（对于非Mock或仅修改请求的情况）
            self._record_request_data(flow, domain, path)

        except Exception as e:
            logger.error(f"in request handler: {e}")

    def response(self, flow: http.HTTPFlow) -> None:
        """处理响应"""
        try:
            # ❌ 不再使用 _apply_mock_modifications
            # mock_type="request" 只修改请求，不应该修改响应
            # 如果需要修改响应，应该用 mock_type="response" 或 "both"
            # if hasattr(flow, 'mock_rule') and flow.mock_rule:
            #     self._apply_mock_modifications(flow, flow.mock_rule)

            self._finalize_response_data(flow, self._build_response_data(flow))

        except Exception as e:
            logger.error(f"in response handler: {e}")

    def _build_response_data(self, flow: http.HTTPFlow) -> Dict:
        response_start = flow.request.timestamp_start or time.time()
        response_end = flow.response.timestamp_end or time.time()
        response_time = max(0, int((response_end - response_start) * 1000))
        connection_payload = self._flow_connection_payload(flow)
        timing_payload = self._flow_timing_payload(flow)

        status_code = flow.response.status_code
        request_status = "error" if status_code >= 400 else "completed"
        image_preview_payload = self._image_preview_payload(flow.response, flow.id)
        binary_payload = None if image_preview_payload else self._binary_response_payload(flow.response, flow.id)
        response_text = ""
        response_text_truncated = False
        if not image_preview_payload and not binary_payload:
            response_text, response_text_truncated = self._safe_message_text_with_truncation(flow.response)

        return {
            "id": flow.id,
            "response_status": status_code,
            "response_headers": dict(flow.response.headers),
            "response_body": (
                f"[图片响应：{image_preview_payload.get('response_content_type')}, "
                f"{image_preview_payload.get('response_body_size', 0)} bytes]"
                if image_preview_payload else (
                    binary_payload["response_body"] if binary_payload else response_text
                )
            ),
            "response_body_truncated": response_text_truncated,
            "response_body_available": False,
            "response_time": response_time,
            "status": request_status,
            **connection_payload,
            **timing_payload,
            **image_preview_payload,
            **(binary_payload or {}),
        }

    def _finalize_response_data(self, flow: http.HTTPFlow, response_data: Dict) -> None:
        """合并响应数据并广播。Mock 短路响应也走这里，避免录制/列表停在 pending。"""
        existing_request = self.request_index.get(flow.id)
        if existing_request:
            existing_request.update(response_data)
            self._invalidate_live_payload(flow.id)

        self._update_request_in_db(flow.id, response_data)
        self._broadcast_response_async(response_data, existing_request)

        try:
            self._update_scenarios_response(flow.id, response_data)
        except Exception as e:
            logger.error(f"updating scenarios response: {e}")

    def _check_mock_rules(self, method: str, url: str) -> Optional[Dict]:
        """检查是否有匹配的 Mock 规则"""
        db = None
        try:
            db = SessionLocal()
            rules = db.query(MockRule).filter(
                MockRule.method == method,
                MockRule.is_enabled == 1
            ).order_by(MockRule.priority.desc(), MockRule.id.desc()).all()

            logger.debug(f"[Mock] 检查 Mock 规则: method={method}, url={url}")
            logger.debug(f"[Mock] 找到 {len(rules)} 条启用的 {method} 规则")

            for rule in rules:
                logger.debug(f"[Mock] 尝试匹配规则: {rule.name}, pattern={rule.url_pattern}")
                if self._match_url_pattern(url, rule.url_pattern):
                    logger.info(f"[Mock] ✅ 规则匹配成功: {rule.name}")
                    mock_response = {
                        "status": rule.mock_response_status,
                        "headers": rule.mock_response_headers or {},
                        "body": rule.mock_response_body or "",
                        "request_body": rule.mock_request_body or "",
                        "request_headers": rule.mock_request_headers or {},
                        "mock_type": getattr(rule, 'mock_type', 'response'),
                        "delay": rule.delay_ms,
                        "rule_id": rule.id,
                        "rule_name": rule.name
                    }
                    return mock_response
                else:
                    logger.debug(f"[Mock] ❌ 规则不匹配: {rule.name}")

            logger.debug(f"[Mock] 没有找到匹配的 Mock 规则")
            return None

        except Exception as e:
            logger.error(f"[Mock] Error checking mock rules: {e}", exc_info=True)
            return None
        finally:
            if db:
                db.close()

    def _match_url_pattern(self, url: str, pattern: str) -> bool:
        """
        URL 模式匹配，支持多种匹配方式：
        1. 完全匹配: https://api.example.com/path
        2. 通配符匹配: https://api.example.com/path*
        3. 路径参数匹配: https://api.example.com/users/{id}
        4. 忽略查询参数: https://api.example.com/path (自动忽略?后的参数)
        """
        logger.debug(f"[Mock] 匹配检查: url='{url}', pattern='{pattern}'")
        pattern = (pattern or "").strip()
        if not pattern:
            return False

        # 如果pattern以 ? 结尾，表示忽略所有查询参数
        if pattern.endswith('?'):
            pattern = pattern[:-1]
            url_base = url.split('?')[0]
            pattern_base = pattern.split('?')[0]
            result = url_base == pattern_base
            logger.debug(f"[Mock] 忽略查询参数匹配: {result}")
            return result

        url_to_match = url.split('?')[0] if '?' not in pattern else url

        # 支持通配符和 {id} 这类路径参数。路径参数只匹配单个路径段，避免跨层级误命中。
        if "*" in pattern or "{" in pattern:
            regex = re.escape(pattern)
            regex = re.sub(r"\\\{[^/{}]+\\\}", r"[^/?#]+", regex)
            regex = regex.replace(r"\*", ".*")
            result = re.fullmatch(regex, url_to_match) is not None
            logger.debug(f"[Mock] 参数化/通配符匹配: {result}")
            return result

        result = url_to_match == pattern
        logger.debug(f"[Mock] 完全匹配: {result}")
        return result

    def _record_request_data(self, flow: http.HTTPFlow, domain: str, path: str) -> None:
        """记录请求数据到实时监控"""
        try:
            request_body_payload = self._request_body_payload(flow.request)
            connection_payload = self._flow_connection_payload(flow)
            timing_payload = self._flow_timing_payload(flow)
            request_data = {
                "id": flow.id,
                "method": flow.request.method,
                "url": flow.request.pretty_url,
                "domain": domain,
                "path": path,
                "headers": dict(flow.request.headers),
                "timestamp": time.time(),
                "status": "pending",
                **connection_payload,
                **timing_payload,
                **request_body_payload,
            }

            # 添加到内存列表
            self.requests.append(request_data)
            self.request_index[flow.id] = request_data
            db_id = self._save_request_to_db(request_data)
            if db_id is not None:
                request_data["__db_id"] = db_id
                self.request_db_ids[str(flow.id)] = db_id

            # 内存限制：防止无限累积导致内存爆炸和 UI 卡死
            # 默认保留最近的 5000 个请求（可在配置中调整）
            self._trim_memory_requests()

            # 广播到WebSocket客户端
            self._broadcast_request_async(request_data)

            # 尝试录制到场景测试（延迟导入避免循环依赖）
            try:
                self._record_to_scenarios(request_data)
            except Exception as e:
                logger.error(f"recording to scenarios: {e}")

            # 自动捕获 Host 映射
            resolved_ip = request_data.get("resolved_ip")
            if resolved_ip and domain:
                try:
                    self._auto_capture_host_mapping(domain, resolved_ip)
                except Exception as e:
                    logger.error(f"Error auto-capturing host mapping: {e}")

        except Exception as e:
            logger.error(f"Error recording request data: {e}")

    def _apply_mock_response(self, flow: http.HTTPFlow, mock_response: Dict) -> None:
        """应用 Mock 响应（仅 Mock 响应体，不 Mock 响应头）"""
        try:
            logger.info(f"[Mock] 应用 Mock 响应: rule_name={mock_response.get('rule_name')}, status={mock_response['status']}")

            # 应用延迟
            if mock_response.get("delay", 0) > 0:
                delay_sec = mock_response["delay"] / 1000.0
                logger.info(f"[Mock] 延迟 {delay_sec} 秒")
                time.sleep(delay_sec)

            # 创建 Mock 响应。
            from mitmproxy.http import Response
            from sqlalchemy.sql import func

            # 构建响应头：保留用户配置，并补齐必要的 Content-Type 和 CORS 头
            headers = dict(mock_response.get("headers") or {})
            headers.setdefault("Content-Type", "application/json")

            origin = flow.request.headers.get("Origin", "*")
            headers.setdefault("Access-Control-Allow-Origin", origin)
            headers.setdefault("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS")
            headers.setdefault("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With")
            headers.setdefault("Access-Control-Allow-Credentials", "true")
            headers.setdefault("Access-Control-Max-Age", "3600")

            body = mock_response["body"]
            logger.info(f"[Mock] 响应体长度: {len(body)} 字符")

            # 创建响应对象
            flow.response = Response.make(
                status_code=mock_response["status"],
                content=body.encode('utf-8') if body else b'',
                headers=headers
            )

            logger.info(f"[Mock] ✅ Mock 响应已应用: {mock_response['status']} for {flow.request.pretty_url}")
            self._finalize_response_data(flow, self._build_response_data(flow))

            # 更新命中次数
            db = None
            try:
                db = SessionLocal()
                rule = db.query(MockRule).filter(MockRule.id == mock_response.get('rule_id')).first()
                if rule:
                    rule.hit_count = (rule.hit_count or 0) + 1
                    rule.last_hit_at = func.now()
                    db.commit()
                    logger.info(f"[Mock] 更新规则命中次数: {rule.hit_count}")
            except Exception as e:
                logger.error(f"[Mock] 更新命中次数失败: {e}", exc_info=True)
            finally:
                if db:
                    db.close()

        except Exception as e:
            logger.error(f"[Mock] Error applying mock response: {e}", exc_info=True)

    def _apply_mock_request_mutations(self, flow: http.HTTPFlow, mock_rule: Dict) -> bool:
        """Apply request-side mock changes before the request is sent upstream."""
        changed = False
        request_headers = mock_rule.get("request_headers") or {}
        if isinstance(request_headers, dict):
            for raw_name, raw_value in request_headers.items():
                name = str(raw_name or "").strip()
                if not name:
                    continue
                if raw_value is None:
                    try:
                        flow.request.headers.pop(name, None)
                    except Exception:
                        pass
                else:
                    flow.request.headers[name] = str(raw_value)
                changed = True

        request_body = mock_rule.get("request_body")
        if isinstance(request_body, str) and request_body.strip():
            body_bytes = request_body.encode("utf-8")
            flow.request.content = body_bytes
            flow.request.headers["Content-Length"] = str(len(body_bytes))
            changed = True

        return changed

    def _apply_mock_modifications(self, flow: http.HTTPFlow, mock_rule: Dict) -> None:
        """应用Mock篡改（按需修改响应）"""
        try:
            # 应用延迟
            if mock_rule.get("delay", 0) > 0:
                time.sleep(mock_rule["delay"] / 1000.0)

            # 篡改状态码（如果设置了且不是默认值）
            if mock_rule.get("status") and mock_rule["status"] != 200:
                flow.response.status_code = mock_rule["status"]
                logger.debug(f"Modified status code to {mock_rule['status']} for {flow.request.pretty_url}")

            # 篡改响应头（如果设置了）
            if mock_rule.get("headers"):
                for key, value in mock_rule["headers"].items():
                    flow.response.headers[key] = value
                logger.debug(f"Modified headers for {flow.request.pretty_url}")

            # 篡改响应体（如果设置了）
            if mock_rule.get("body"):
                flow.response.content = mock_rule["body"].encode('utf-8')
                logger.debug(f"Modified response body for {flow.request.pretty_url}")

        except Exception as e:
            logger.error(f"applying mock modifications: {e}")
            import traceback
            traceback.print_exc()

    def _save_request_to_db(self, request_data: Dict) -> Optional[int]:
        """保存请求到数据库"""
        if not self._get_filter_config().get("auto_save_enabled", False):
            return None
        db = None
        try:
            db = SessionLocal()
            db_request = Request(
                project_id=1,  # 默认项目ID
                method=request_data["method"],
                url=request_data["url"],
                domain=request_data["domain"],
                path=request_data["path"],
                headers=request_data.get("headers") or {},
                request_body=request_data.get("request_body") or "",
                request_body_binary=request_data.get("__request_body_bytes"),
                status=request_data.get("status") or "pending",
                extra=self._extra_payload(request_data) or None,
            )
            db.add(db_request)
            db.commit()
            db.refresh(db_request)
            request_data.pop("__request_body_bytes", None)
            return int(db_request.id)
        except Exception as e:
            if db:
                db.rollback()
            logger.error(f"saving request to database: {e}")
            return None
        finally:
            if db:
                db.close()

    def _update_request_in_db(self, request_id: str, response_data: Dict) -> None:
        """更新数据库中的请求记录"""
        if not self._get_filter_config().get("auto_save_enabled", False):
            return
        request_key = str(request_id)
        db_id = None
        live_request = self.request_index.get(request_key)
        if live_request:
            db_id = live_request.get("__db_id")
        if db_id is None:
            db_id = self.request_db_ids.get(request_key)
        if db_id is None:
            return

        try:
            db = SessionLocal()
            try:
                db_request = db.query(Request).filter(Request.id == int(db_id)).first()
                if db_request:
                    response_status = response_data.get("response_status")
                    db_request.response_status = response_status
                    db_request.response_headers = response_data.get("response_headers") or {}
                    db_request.response_body = response_data.get("response_body") or ""
                    db_request.response_body_binary = response_data.get("__response_body_bytes")
                    db_request.response_time = response_data.get("response_time")
                    db_request.status = response_data.get("status") or (
                        "pending"
                        if response_status is None
                        else "error" if int(response_status) >= 400 else "completed"
                    )
                    db_request.extra = {
                        **(db_request.extra if isinstance(db_request.extra, dict) else {}),
                        **self._extra_payload(response_data),
                    } or None
                    db.commit()
                    response_data.pop("__response_body_bytes", None)
                    if live_request:
                        live_request.pop("__response_body_bytes", None)
                self.request_db_ids.pop(request_key, None)
            except Exception as e:
                db.rollback()
                logger.error(f"updating request in database: {e}")
            finally:
                db.close()
        except Exception as e:
            logger.error(f"in database session: {e}")

    def _record_to_scenarios(self, request_data: Dict) -> None:
        """将请求录制到活跃的场景测试中"""
        try:
            # 延迟导入避免循环依赖
            from app.services.scenario_service import scenario_service

            # 遍历所有活跃的录制会话
            for scenario_id in list(scenario_service.recording_sessions.keys()):
                try:
                    scenario_service.record_request(scenario_id, request_data)
                except Exception as e:
                    logger.error(f"recording request to scenario {scenario_id}: {e}")
        except ImportError:
            # 如果场景服务不可用，静默忽略
            pass
        except Exception as e:
            logger.error(f"in scenario recording: {e}")

    def _update_scenarios_response(self, request_id: str, response_data: Dict) -> None:
        """更新场景录制中的响应数据"""
        try:
            # 延迟导入避免循环依赖
            from app.services.scenario_service import scenario_service

            # 遍历所有活跃的录制会话
            for scenario_id in list(scenario_service.recording_sessions.keys()):
                try:
                    scenario_service.update_request_response(scenario_id, request_id, self.get_full_live_payload(response_data))
                except Exception as e:
                    logger.error(f"updating response in scenario {scenario_id}: {e}")
        except ImportError:
            # 如果场景服务不可用，静默忽略
            pass
        except Exception as e:
            logger.error(f"in scenario response update: {e}")

    def start_proxy(self, host: str = "0.0.0.0", port: int = 8889) -> None:
        """启动代理服务"""
        try:
            if self.proxy_thread and self.proxy_thread.is_alive():
                if self.is_running and self.listen_host == host and self.listen_port == port:
                    logger.info(f"Proxy already running on {host}:{port}")
                    return
                raise RuntimeError(
                    f"代理仍在 {self.listen_host or host}:{self.listen_port or port} 运行或停止中，请稍后重试"
                )

            if self.is_running and self.master:
                if self.listen_host == host and self.listen_port == port:
                    logger.info(f"Proxy already running on {host}:{port}")
                    return
                raise RuntimeError(
                    f"代理已在 {self.listen_host}:{self.listen_port} 运行，切换端口请先停止当前代理"
                )

            self._assert_port_available(host, port)

            # 确保证书存在
            logger.info("检查证书...")
            cert_exists = cert_manager.ensure_certificates_exist()

            if not cert_exists:
                logger.warning(" 证书生成失败，将使用 mitmproxy 默认证书")
                # 不设置 confdir，让 mitmproxy 使用默认位置自动生成

            # 配置 mitmproxy 选项
            opts = Options(
                listen_host=host,
                listen_port=port,
                ssl_insecure=True  # 允许不安全的SSL连接
            )

            # 只在证书存在时设置自定义证书目录
            if cert_exists:
                opts.confdir = str(cert_manager.cert_dir)
                logger.info(f" 使用自定义证书目录: {cert_manager.cert_dir}")
            else:
                logger.info(f" 使用 mitmproxy 默认证书目录")

            # NetProxy 自己已经在 UI 中展示流量，关闭 mitmdump 的逐请求 stdout 输出，
            # 避免高并发抓包时终端日志拖慢主进程或造成桌面应用假死。
            proxy_loop = asyncio.new_event_loop()
            master = DumpMaster(opts, loop=proxy_loop, with_termlog=False, with_dumper=False)
            master.addons.add(self)
            self.master = master
            self.proxy_loop = proxy_loop
            self.is_running = True
            logger.debug(f" ProxyService addon added to master: {self}")
            logger.debug(f" Master addons: {len(master.addons)}")

            # 在新线程中运行代理
            proxy_thread = threading.Thread(
                target=self._run_proxy,
                args=(master, proxy_loop),
                name="netproxy-mitmproxy",
            )
            proxy_thread.daemon = True
            proxy_thread.start()
            self.proxy_thread = proxy_thread
            self._wait_until_listening(host, port)
            self.listen_host = host
            self.listen_port = port

            logger.info(f"server started on {host}:{port}")
            logger.info(f"directory: {cert_manager.cert_dir}")
            logger.info(f"files:")
            cert_info = cert_manager.get_certificate_info()
            for cert_file in cert_info.get("cert_files", []):
                logger.debug(f"  - {cert_file['name']}: {cert_file['path']}")

        except Exception as e:
            logger.error(f"starting proxy: {e}")
            master = self.master
            if master:
                try:
                    self._shutdown_master(master)
                except Exception:
                    pass
            proxy_thread = self.proxy_thread
            thread_still_alive = False
            if proxy_thread and proxy_thread.is_alive():
                proxy_thread.join(timeout=5)
                thread_still_alive = proxy_thread.is_alive()
            if thread_still_alive:
                self.is_running = True
                self.listen_host = host
                self.listen_port = port
                logger.error("proxy thread is still alive after startup failure; keeping handles for later shutdown")
            else:
                self.is_running = False
                self.master = None
                self.proxy_thread = None
                self.proxy_loop = None
                self.listen_host = None
                self.listen_port = None
            raise RuntimeError(f"代理启动失败: {e}") from e

    def _run_proxy(self, master: DumpMaster, loop: asyncio.AbstractEventLoop) -> None:
        """运行代理服务"""
        try:
            logger.debug(f"Starting mitmproxy with options: {master.options}")
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(master.run())
            finally:
                loop.close()
        except Exception as e:
            logger.error(f"running proxy: {e}")
            import traceback
            traceback.print_exc()
        finally:
            if self.master is master:
                self.is_running = False

    def _shutdown_master(self, master: DumpMaster) -> None:
        """先关闭 mitmproxy 监听 socket，再停止 master 事件循环。"""
        try:
            proxyserver = master.addons.get("proxyserver") if getattr(master, "addons", None) else None
            servers = getattr(proxyserver, "servers", None)
            event_loop = getattr(master, "event_loop", None)
            if servers and event_loop and event_loop.is_running():
                future = asyncio.run_coroutine_threadsafe(servers.update([]), event_loop)
                future.result(timeout=3)
        except Exception as e:
            logger.warning(f"closing proxy listeners before shutdown failed: {e}")

        master.shutdown()

    def stop_proxy(self) -> None:
        """停止代理服务"""
        try:
            master = self.master
            proxy_thread = self.proxy_thread

            if master:
                self._shutdown_master(master)

            if proxy_thread and proxy_thread.is_alive():
                proxy_thread.join(timeout=5)
                if proxy_thread.is_alive():
                    raise RuntimeError("代理停止超时，后台监听线程仍在运行")

            self.proxy_thread = None
            self.master = None
            self.proxy_loop = None
            self.is_running = False
            self.listen_host = None
            self.listen_port = None
            logger.info("server stopped")
        except Exception as e:
            logger.error(f"stopping proxy: {e}")
            raise

    def get_requests(self, limit: int = None) -> List[Dict]:
        """获取实时请求列表，服务端硬限制返回数量，避免首屏大包卡死。"""
        if not self.requests:
            return []

        default_limit = int(getattr(settings, "proxy_live_request_limit", 500))
        max_limit = int(getattr(settings, "proxy_live_request_limit_max", 1000))
        try:
            requested_limit = int(limit if limit is not None else default_limit)
        except (TypeError, ValueError):
            requested_limit = default_limit
        requested_limit = max(1, min(requested_limit, max_limit, self._effective_max_requests()))
        return [self._get_cached_live_payload(request) for request in self.requests[-requested_limit:]]

    def append_synthetic_exchange(self, request_data: Dict, response_data: Optional[Dict] = None) -> Dict:
        """写入非 mitmproxy 线程产生的请求，例如监控详情里的手动重发。"""
        request_payload = dict(request_data or {})
        request_id = str(
            request_payload.get("id")
            or (response_data or {}).get("id")
            or f"synthetic-{time.time_ns()}"
        )
        request_payload["id"] = request_id

        self.requests.append(request_payload)
        self.request_index[request_id] = request_payload
        db_id = self._save_request_to_db(request_payload)
        if db_id is not None:
            request_payload["__db_id"] = db_id
            self.request_db_ids[request_id] = db_id
        self._invalidate_live_payload(request_id)
        self._trim_memory_requests()
        self._broadcast_request_async(request_payload)

        if response_data is not None:
            response_payload = dict(response_data)
            response_payload["id"] = request_id
            stored_request = self.request_index.get(request_id, request_payload)
            stored_request.update(response_payload)
            self.request_index[request_id] = stored_request
            self._invalidate_live_payload(request_id)
            self._update_request_in_db(request_id, response_payload)
            self._broadcast_response_async(response_payload, stored_request)

        return self._get_cached_live_payload(self.request_index[request_id])

    def clear_requests(self) -> None:
        """清空请求列表"""
        self.requests.clear()
        self.request_index.clear()
        self.request_db_ids.clear()
        self.live_payload_cache.clear()
        self._clear_image_previews()
        logger.info("cleared")

    def _trim_memory_requests(self) -> None:
        max_requests = self._effective_max_requests()
        if len(self.requests) <= max_requests:
            return

        self.requests = self.requests[-max_requests:]
        self.request_index = {str(req.get("id")): req for req in self.requests if req.get("id")}
        live_ids = set(self.request_index.keys())
        max_db_ids = max_requests * 2
        for stale_id in list(self.request_db_ids.keys()):
            if len(self.request_db_ids) <= max_db_ids:
                break
            if stale_id not in live_ids:
                self.request_db_ids.pop(stale_id, None)
        for key in list(self.live_payload_cache.keys()):
            if key not in live_ids:
                self.live_payload_cache.pop(key, None)
        for key in list(self.image_previews.keys()):
            if key not in live_ids:
                old = self.image_previews.pop(key, None)
                if old:
                    self.image_preview_total_bytes -= int(old.get("size", 0))
        self.image_preview_order = [key for key in self.image_preview_order if key in self.image_previews]
        logger.debug(f"Memory requests trimmed to {max_requests}")

    def _effective_max_requests(self) -> int:
        try:
            max_requests = int(getattr(settings, "proxy_max_requests", self.max_requests))
        except (TypeError, ValueError):
            max_requests = self.max_requests

        try:
            config_limit = int((self._get_filter_config() or {}).get("max_memory_requests") or 0)
            if config_limit > 0:
                max_requests = config_limit
        except Exception:
            pass

        return max(1, max_requests)

    def _clear_image_previews(self) -> None:
        self.image_previews.clear()
        self.image_preview_order.clear()
        self.image_preview_total_bytes = 0

    def _apply_region_headers(self, flow: http.HTTPFlow) -> None:
        """应用地区配置和自定义headers"""
        try:
            # 使用缓存避免频繁数据库查询
            current_time = time.time()
            if (self._region_cache is None or
                current_time - self._region_cache_time > self._cache_timeout):

                db = SessionLocal()
                try:
                    # 获取代理地区设置，预加载active_region关系
                    setting = db.query(ProxyRegionSetting).filter(
                        ProxyRegionSetting.user_id == 1
                    ).first()

                    # 预加载active_region数据，避免lazy loading问题
                    if setting and setting.active_region:
                        # 访问active_region属性以触发加载
                        _ = setting.active_region.ip_address

                    self._region_cache = setting
                    self._region_cache_time = current_time
                finally:
                    db.close()

            setting = self._region_cache

            # 只有当地区切换开启时才处理
            if not setting or not setting.enable_region_switch:
                return

            # 先确保移除不需要传递的头
            for header_name in ["X-Real-IP", "X-Region"]:
                if header_name in flow.request.headers:
                    del flow.request.headers[header_name]

            # 应用地区IP：只保留 X-Forwarded-For，用于后端日志/调试；不再传递 X-Real-IP / X-Region
            if setting.active_region and setting.active_region.ip_address:
                flow.request.headers["X-Forwarded-For"] = setting.active_region.ip_address
                logger.debug(f"[Region] 已应用地区IP到 X-Forwarded-For: {setting.active_region.display_name} ({setting.active_region.ip_address})")
            else:
                logger.debug(f"[Region] 地区切换已开启但未选择地区，跳过地区header设置")

            # 应用自定义headers（无论是否选择地区都会应用）
            if setting.custom_headers:
                try:
                    custom_headers = json.loads(setting.custom_headers)
                    if not isinstance(custom_headers, dict):
                        logger.warning(f"[Region] 自定义headers必须是 JSON 对象: {setting.custom_headers}")
                        return
                    for header_name, header_value in custom_headers.items():
                        if header_name and header_value:
                            flow.request.headers[header_name] = str(header_value)
                            logger.debug(f"[Region] 已应用自定义header: {header_name}")
                except json.JSONDecodeError:
                    logger.warning(f"[Region] 自定义headers格式错误: {setting.custom_headers}")

        except Exception as e:
            logger.error(f"Error applying region headers: {e}")

    def clear_region_cache(self) -> None:
        """清除地区配置缓存"""
        self._region_cache = None
        self._region_cache_time = 0

    def _broadcast_request_async(self, request_data: Dict) -> None:
        """从 mitmproxy 线程安全地将请求推送到 WebSocket（投递到主事件循环）"""
        self._schedule_broadcast({"type": "request", "data": self._get_cached_live_payload(request_data)})

    def _broadcast_response_async(self, response_data: Dict, request_data: Optional[Dict] = None) -> None:
        """从 mitmproxy 线程安全地将响应推送到 WebSocket（投递到主事件循环）"""
        if not request_data:
            logger.debug("Skipping orphan response broadcast for request id %s", response_data.get("id"))
            return
        self._schedule_broadcast({"type": "request", "data": self._get_cached_live_payload(request_data)})
        self._schedule_broadcast({"type": "response", "data": self._live_payload(response_data)})

    def get_current_region_info(self) -> Dict:
        """获取当前地区信息"""
        try:
            db = SessionLocal()
            try:
                setting = db.query(ProxyRegionSetting).filter(
                    ProxyRegionSetting.user_id == 1
                ).first()

                if setting and setting.active_region:
                    return {
                        "region": setting.active_region.to_dict(),
                        "enable_region_switch": setting.enable_region_switch,
                        "custom_headers": setting.custom_headers or "{}"
                    }

                return {
                    "region": None,
                    "enable_region_switch": False,
                    "custom_headers": "{}"
                }
            finally:
                db.close()
        except Exception as e:
            logger.error(f"getting region info: {e}")
            return {
                "region": None,
                "enable_region_switch": False,
                "custom_headers": "{}"
            }

    def _get_delay_config(self):
        """获取延迟配置（带缓存）"""
        current_time = time.time()

        # 检查缓存是否有效
        if (self._delay_cache is not None and
            current_time - self._delay_cache_time < self._cache_timeout):
            return self._delay_cache

        try:
            db = SessionLocal()
            try:
                # 获取默认启用的延迟配置
                config = db.query(DelayConfig).filter(
                    DelayConfig.is_default == True,
                    DelayConfig.is_enabled == True
                ).first()

                if config:
                    domain_delays = {}
                    if config.domain_delay_config:
                        try:
                            domain_delays = json.loads(config.domain_delay_config)
                        except json.JSONDecodeError:
                            domain_delays = {}

                    self._delay_cache = {
                        "global_delay_enabled": config.global_delay_enabled,
                        "global_delay_ms": config.global_delay_ms,
                        "domain_delay_enabled": config.domain_delay_enabled,
                        "domain_delays": domain_delays,
                        "random_delay_enabled": config.random_delay_enabled,
                        "random_delay_min": config.random_delay_min,
                        "random_delay_max": config.random_delay_max
                    }
                else:
                    self._delay_cache = {
                        "global_delay_enabled": False,
                        "global_delay_ms": 0,
                        "domain_delay_enabled": False,
                        "domain_delays": {},
                        "random_delay_enabled": False,
                        "random_delay_min": 0,
                        "random_delay_max": 0
                    }

                self._delay_cache_time = current_time
                return self._delay_cache

            finally:
                db.close()
        except Exception as e:
            logger.error(f"getting delay config: {e}")
            return {
                "global_delay_enabled": False,
                "global_delay_ms": 0,
                "domain_delay_enabled": False,
                "domain_delays": {},
                "random_delay_enabled": False,
                "random_delay_min": 0,
                "random_delay_max": 0
            }

    def _apply_network_delay(self, flow: http.HTTPFlow) -> None:
        """应用网络延迟"""
        try:
            delay_config = self._get_delay_config()
            delay_ms = 0

            domain = self._flow_host(flow)

            # 检查域名特定延迟（支持通配符匹配）
            if delay_config["domain_delay_enabled"] and delay_config["domain_delays"]:
                matched_domain = None
                for domain_pattern, domain_config in delay_config["domain_delays"].items():
                    # 使用 fnmatch 支持通配符匹配（如 *.example.test, api-*.example.test）
                    if fnmatch.fnmatch(domain, domain_pattern):
                        if domain_config.get("enabled", True):
                            # 如果匹配到多个，使用第一个匹配的配置
                            if matched_domain is None:
                                matched_domain = domain_pattern
                                delay_ms = domain_config.get("delay_ms", 0)
                                break

            # 如果没有匹配的域名延迟，检查全局延迟
            if delay_ms == 0 and delay_config["global_delay_enabled"]:
                delay_ms = delay_config["global_delay_ms"]

            # 检查随机延迟
            if delay_config["random_delay_enabled"]:
                random_delay = random.randint(
                    delay_config["random_delay_min"],
                    delay_config["random_delay_max"]
                )
                delay_ms += random_delay

            # 应用延迟
            if delay_ms > 0:
                time.sleep(delay_ms / 1000.0)  # 转换为秒

        except Exception as e:
            logger.error(f"applying network delay: {e}")

    def refresh_delay_cache(self):
        """刷新延迟配置缓存"""
        self._delay_cache = None
        self._delay_cache_time = 0

    def _should_process_request(self, domain: str) -> bool:
        """检查是否应该处理该域名的请求"""
        try:
            filter_config = self._get_filter_config()

            # 如果未启用白名单，处理所有请求
            if not filter_config.get("enable_whitelist", False):
                return True

            # 获取白名单
            whitelist = self._get_whitelist()
            if not whitelist:
                # 如果启用了白名单但没有配置任何规则，不处理任何请求
                return False

            # 检查域名是否匹配白名单
            for pattern in whitelist:
                if fnmatch.fnmatch(domain, pattern):
                    return True

            return False

        except Exception as e:
            logger.error(f"checking domain whitelist: {e}")
            # 出错时默认处理请求
            return True

    def _get_filter_config(self) -> Dict:
        """获取过滤配置（带缓存）"""
        current_time = time.time()

        # 检查缓存是否有效
        if (self._filter_config_cache is not None and
            current_time - self._filter_config_cache_time < self._cache_timeout):
            return self._filter_config_cache

        try:
            db = SessionLocal()
            try:
                config = db.query(ProxyFilterConfig).filter(
                    ProxyFilterConfig.user_id == 1
                ).first()

                if config:
                    self._filter_config_cache = {
                        "enable_whitelist": config.enable_whitelist,
                        "auto_save_enabled": config.auto_save_enabled,
                        "max_memory_requests": config.max_memory_requests
                    }
                else:
                    self._filter_config_cache = {
                        "enable_whitelist": False,
                        "auto_save_enabled": False,
                        "max_memory_requests": self.max_requests
                    }

                self._filter_config_cache_time = current_time
                return self._filter_config_cache

            finally:
                db.close()
        except Exception as e:
            logger.error(f"getting filter config: {e}")
            return {
                "enable_whitelist": False,
                "auto_save_enabled": False,
                "max_memory_requests": self.max_requests
            }

    def _get_whitelist(self) -> List[str]:
        """获取域名白名单（带缓存）"""
        current_time = time.time()

        # 检查缓存是否有效
        if (self._whitelist_cache is not None and
            current_time - self._whitelist_cache_time < self._cache_timeout):
            return self._whitelist_cache

        try:
            db = SessionLocal()
            try:
                whitelists = db.query(DomainWhitelist).filter(
                    DomainWhitelist.is_enabled == True
                ).all()

                self._whitelist_cache = [item.domain_pattern for item in whitelists]
                self._whitelist_cache_time = current_time
                return self._whitelist_cache

            finally:
                db.close()
        except Exception as e:
            logger.error(f"getting whitelist: {e}")
            return []

    def refresh_whitelist_cache(self):
        """刷新白名单缓存"""
        self._whitelist_cache = None
        self._whitelist_cache_time = 0

    def refresh_filter_config(self):
        """刷新过滤配置缓存"""
        self._filter_config_cache = None
        self._filter_config_cache_time = 0

    def get_memory_requests_count(self) -> int:
        """获取内存中的请求数量"""
        return len(self.requests)

    def clear_memory_requests(self) -> None:
        """清空内存中的请求"""
        self.requests.clear()
        self.request_index.clear()
        self.request_db_ids.clear()
        self.live_payload_cache.clear()
        self._clear_image_previews()
        logger.info("requests cleared")

    def start_capturing(self) -> None:
        """开始抓包"""
        self.is_capturing = True
        logger.info("capturing started")

    def stop_capturing(self) -> None:
        """停止抓包"""
        self.is_capturing = False
        logger.info("capturing stopped")

    def toggle_capturing(self) -> bool:
        """切换抓包状态"""
        self.is_capturing = not self.is_capturing
        status = "started" if self.is_capturing else "stopped"
        logger.info(f"Request capturing {status}")
        return self.is_capturing

    def _get_host_mappings(self) -> Dict[str, str]:
        """
        获取当前激活环境的 Host 映射配置
        返回 {domain: ip} 字典
        """
        current_time = time.time()

        # 检查缓存是否有效
        if (self._host_mapping_cache is not None and
            current_time - self._host_mapping_cache_time < self._cache_timeout):
            return self._host_mapping_cache

        try:
            db = SessionLocal()
            try:
                from app.models.environment import Environment

                # 获取当前激活且启用的环境
                active_env = db.query(Environment).filter(
                    Environment.is_active == True,
                    Environment.is_enabled == True
                ).first()

                if not active_env or not active_env.host_mappings:
                    self._host_mapping_cache = {}
                    self._host_mapping_cache_time = current_time
                    return {}

                # 解析 host_mappings (类似 hosts 文件格式)
                # 格式: IP domain1 domain2 ...
                # 示例:
                # 192.0.2.10 api-health-test.example.test
                # 192.0.2.11 api-ms-test.example.org api-order-test.example.org
                logger.debug(f"[Host Mapping] 当前激活环境: {active_env.name}")
                logger.debug(f"[Host Mapping] 配置内容:\n{active_env.host_mappings}")

                mappings = self._parse_host_mappings_text(active_env.host_mappings)
                for domain, ip in mappings.items():
                    logger.debug(f"[Host Mapping] 添加映射: {domain} -> {ip}")

                self._host_mapping_cache = mappings
                self._host_mapping_cache_time = current_time
                logger.debug(f"[Host Mapping] 加载映射配置完成: {len(mappings)} 条规则")

                return mappings

            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error getting host mappings: {e}")
            return {}

    @staticmethod
    def _normalize_mapping_domain(domain: str) -> str:
        return str(domain or "").strip().rstrip(".").lower()

    @staticmethod
    def _is_valid_mapping_domain(domain: str) -> bool:
        normalized = ProxyService._normalize_mapping_domain(domain)
        return bool(normalized) and "/" not in normalized and ":" not in normalized and normalized != "#"

    @staticmethod
    def _parse_host_mappings_text(host_mappings: str) -> Dict[str, str]:
        """Parse hosts-style text into {normalized_domain: ip}; supports inline comments."""
        import ipaddress

        mappings: Dict[str, str] = {}
        for raw_line in str(host_mappings or "").splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue

            parts = line.split()
            if len(parts) < 2:
                logger.warning(f"[Host Mapping] 跳过格式错误的行: {raw_line.strip()}")
                continue

            ip = parts[0].strip()
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                logger.warning(f"[Host Mapping] 跳过无效 IP: {ip}")
                continue

            for domain in parts[1:]:
                normalized_domain = ProxyService._normalize_mapping_domain(domain)
                if not ProxyService._is_valid_mapping_domain(normalized_domain):
                    logger.warning(f"[Host Mapping] 跳过无效域名: {domain}")
                    continue
                mappings[normalized_domain] = ip

        return mappings

    def clear_host_mapping_cache(self) -> None:
        """清除 Host 映射缓存"""
        self._host_mapping_cache = None
        self._host_mapping_cache_time = 0
        logger.info("[Host Mapping] 缓存已清除")

    def server_connect(self, data) -> None:
        """
        在连接到服务器之前修改目标地址（用于Host映射）
        这个hook会在每次连接时被调用，包括连接复用的情况
        """
        server = getattr(data, "server", None)
        self._remember_connection_timing(server, server_start_timestamp=time.time())

        try:
            # 获取目标地址
            address = getattr(server, "address", None)
            if not address or len(address) < 2:
                return

            host, port = address[0], address[1]
            normalized_host = self._normalize_mapping_domain(host)
            logger.debug(f"[Host Mapping] server_connect 被调用: {host}:{port}")

            # 只处理域名（不是 IP）。
            import socket
            try:
                socket.inet_aton(host)
                # 如果是 IP 地址，直接返回。
                return
            except socket.error:
                # 不是 IP 地址，继续处理。
                pass

            # 获取Host映射配置
            mappings = self._get_host_mappings()
            if not mappings:
                return

            # 检查是否有匹配的映射
            if normalized_host in mappings:
                target_ip = mappings[normalized_host]
                original_address = server.address

                # 修改目标服务器地址（保持原端口）
                server.address = (target_ip, port)

                logger.info(f"[Host Mapping] ✅ 映射成功: {host}:{port} -> {target_ip}:{port} (原地址: {original_address})")
            else:
                logger.debug(f"[Host Mapping] 未找到映射: {host}")

        except Exception as e:
            logger.error(f"[Host Mapping] server_connect 错误: {e}")
            import traceback
            traceback.print_exc()

    def tls_clienthello(self, data: tls.ClientHelloData) -> None:
        """
        处理 TLS 客户端 Hello（用于 HTTPS Host 映射）
        必须在 TLS 握手前修改目标服务器地址
        """
        logger.debug(f"[Host Mapping HTTPS] ========== tls_clienthello 被调用 ==========")
        try:
            if not data.context.client.sni:
                logger.debug(f"[Host Mapping HTTPS] ❌ 没有SNI，跳过")
                return

            domain = data.context.client.sni
            normalized_domain = self._normalize_mapping_domain(domain)
            logger.debug(f"[Host Mapping HTTPS] 检查域名: {domain}")

            mappings = self._get_host_mappings()
            logger.debug(f"[Host Mapping HTTPS] 当前映射表: {mappings}")

            if not mappings:
                logger.debug(f"[Host Mapping HTTPS] 没有配置映射")
                return

            # 检查是否有匹配的映射
            if normalized_domain in mappings:
                target_ip = mappings[normalized_domain]
                original_address = data.context.server.address

                # 修改目标服务器地址（保持原端口）
                data.context.server.address = (target_ip, data.context.server.address[1])

                logger.info(f"[Host Mapping HTTPS] ✅ 映射成功: {domain} -> {target_ip} (原地址: {original_address})")
            else:
                logger.debug(f"[Host Mapping HTTPS] ❌ 未找到匹配: {domain}")

        except Exception as e:
            logger.error(f"Error in tls_clienthello: {e}")
            import traceback
            traceback.print_exc()

    def _validate_and_resolve_ip(self, address: str) -> str:
        """
        验证地址是否为 IP，如果不是则尝试 DNS 解析。
        返回真实的 IP 地址。
        """
        import socket
        import ipaddress

        try:
            # 尝试解析为 IP 地址，如果成功说明本身就是 IP。
            ipaddress.ip_address(address)
            return address
        except ValueError:
            # 不是有效的 IP 地址，尝试 DNS 解析。
            try:
                resolved_ip = socket.gethostbyname(address)
                logger.debug(f"[DNS Resolution] {address} -> {resolved_ip}")
                return resolved_ip
            except socket.gaierror as e:
                logger.warning(f"[DNS Resolution] Failed to resolve {address}: {e}")
                return address  # 解析失败，返回原地址

    def _apply_host_mapping(self, flow: http.HTTPFlow, domain: str) -> None:
        """
        应用 Host 映射（HTTP 请求）
        HTTPS 请求的映射在 tls_clienthello 中处理
        """
        try:
            # 只处理 HTTP 请求（HTTPS 已在 tls_clienthello 中处理）
            if flow.request.scheme == "https":
                return

            mappings = self._get_host_mappings()
            if not mappings:
                return

            normalized_domain = self._normalize_mapping_domain(domain)
            if normalized_domain in mappings:
                target_ip = mappings[normalized_domain]
                logger.debug(f"[Host Mapping HTTP] {domain} -> {target_ip}")

                # 修改 Host header（可选，根据需求）
                # flow.request.headers["Host"] = domain

                # 注意：HTTP 的目标地址修改需要在连接层面处理
                # 这里主要是日志记录，实际映射在 tls_clienthello 或底层处理

        except Exception as e:
            logger.error(f"Error applying host mapping: {e}")

    def _auto_capture_host_mapping(self, domain: str, resolved_ip: str) -> None:
        """
        自动捕获 Host 映射
        记录访问频繁的域名和 IP，达到阈值时提示用户添加
        """
        try:
            # 导入模型（延迟导入避免循环依赖）
            from app.models.pending_host_mapping import PendingHostMapping, AutoCaptureConfig
            import fnmatch
            import ipaddress

            domain = self._normalize_mapping_domain(domain)
            if not domain:
                return

            # 确保 resolved_ip 是真实的 IP 地址，而不是域名。
            try:
                ipaddress.ip_address(resolved_ip)
            except ValueError:
                # 不是有效的 IP 地址，尝试再次解析。
                resolved_ip = self._validate_and_resolve_ip(resolved_ip)
                # 如果还不是 IP，则放弃。
                try:
                    ipaddress.ip_address(resolved_ip)
                except ValueError:
                    logger.warning(f"[Auto Capture] Invalid IP address: {resolved_ip}, skipping")
                    return

            # 检查自动捕获配置
            db = SessionLocal()
            try:
                config = db.query(AutoCaptureConfig).first()
                if not config or not config.enabled:
                    return

                # 检查是否在忽略列表中
                ignored_domains = config.ignored_domains or []
                for pattern in ignored_domains:
                    if fnmatch.fnmatch(domain, pattern) or domain == pattern:
                        return

                # 检查域名是否已在当前环境的 Host 映射中
                mappings = self._get_host_mappings()
                if domain in mappings:
                    # 域名已配置映射，不需要捕获
                    return

                # 查找或创建待处理记录
                pending = db.query(PendingHostMapping).filter(
                    PendingHostMapping.domain == domain
                ).first()

                if pending:
                    # 更新访问次数
                    pending.access_count += 1

                    # 更新 IP 列表（如果新 IP）
                    ips = pending.resolved_ips or []
                    if resolved_ip not in ips:
                        ips.append(resolved_ip)
                        pending.resolved_ips = ips
                else:
                    # 创建新记录
                    pending = PendingHostMapping(
                        domain=domain,
                        resolved_ips=[resolved_ip],
                        access_count=1,
                        is_ignored=False,
                        is_added=False
                    )
                    db.add(pending)

                db.commit()

                # 检查是否达到阈值
                if pending.access_count == config.access_threshold:
                    logger.info(f"[Auto Capture] 域名 {domain} 访问达到阈值 {config.access_threshold}，建议添加到环境配置")
                    self._schedule_broadcast({
                        "type": "host_mapping_suggestion",
                        "data": {
                            "domain": domain,
                            "resolved_ips": pending.resolved_ips,
                            "access_count": pending.access_count,
                        },
                    })

            finally:
                db.close()

        except Exception as e:
            logger.error(f"Error in auto-capture host mapping: {e}")

# 全局代理服务实例
proxy_service = ProxyService()
