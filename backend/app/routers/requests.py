from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from sqlalchemy import and_, func, or_
from typing import List, Optional, Dict, Any, Union, Tuple, Literal
from uuid import uuid4
from app.models.database import get_db
from app.models.request import REQUEST_EXTRA_FIELDS, Request
from app.models.mock_rule import MockRule
from app.models.project import Project
from app.services.proxy_service import proxy_service
from app.services.request_cleanup_service import clear_captured_requests
from app.services.websocket_manager import websocket_manager
from app.middleware.auth_middleware import get_current_user
from app.models.user import User
from app.config import settings
from pydantic import BaseModel, Field, field_validator, model_validator
from urllib.parse import quote, unquote, urlparse
import httpx
import json
import mimetypes
import time

router = APIRouter(prefix="/api/requests", tags=["requests"])

_ALLOWED_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def _validate_http_method(value: Optional[str]) -> Optional[str]:
    if value is None:
        return value
    method = value.strip().upper()
    if method not in _ALLOWED_HTTP_METHODS:
        raise ValueError(f'HTTP 方法必须是 {"/".join(sorted(_ALLOWED_HTTP_METHODS))} 之一')
    return method

class RequestResponse(BaseModel):
    id: str
    method: str
    url: str
    domain: str
    path: str
    headers: dict
    request_body: str
    response_status: Optional[int] = Field(default=None, ge=100, le=599)
    response_headers: Optional[dict] = None
    response_body: Optional[str] = None
    response_time: Optional[int] = None
    timestamp: float
    status: str
    source: Optional[str] = None
    replayed_from: Optional[str] = None
    replay_original_url: Optional[str] = None
    replay_error: Optional[str] = None
    request_body_kind: Optional[str] = None
    request_content_type: Optional[str] = None
    request_body_size: Optional[int] = None
    request_body_truncated: Optional[bool] = None
    request_body_available: bool = False
    response_body_kind: Optional[str] = None
    response_content_type: Optional[str] = None
    response_body_size: Optional[int] = None
    response_body_truncated: Optional[bool] = None
    response_body_available: bool = False
    response_image_preview_skipped: Optional[bool] = None
    response_image_preview_reason: Optional[str] = None
    resolved_ip: Optional[str] = None
    remote_ip: Optional[str] = None
    server_ip: Optional[str] = None
    client_ip: Optional[str] = None
    client_address: Optional[str] = None
    client_addr: Optional[str] = None
    remote_address: Optional[str] = None
    server_address: Optional[str] = None
    upstream_address: Optional[str] = None
    source_address: Optional[str] = None
    host: Optional[str] = None
    authority: Optional[str] = None
    server_name: Optional[str] = None
    protocol: Optional[str] = None
    scheme: Optional[str] = None
    tls_established: Optional[bool] = None
    tls_version: Optional[str] = None
    cipher_suite: Optional[str] = None
    alpn: Optional[str] = None
    sni: Optional[str] = None
    request_start_timestamp: Optional[float] = None
    request_end_timestamp: Optional[float] = None
    response_start_timestamp: Optional[float] = None
    response_end_timestamp: Optional[float] = None
    server_start_timestamp: Optional[float] = None
    server_tcp_setup_timestamp: Optional[float] = None
    server_tls_setup_timestamp: Optional[float] = None
    dns_start_timestamp: Optional[float] = None
    dns_end_timestamp: Optional[float] = None
    dns_ms: Optional[int] = None
    connect_ms: Optional[int] = None
    tls_ms: Optional[int] = None
    request_ms: Optional[int] = None
    wait_ms: Optional[int] = None
    response_ms: Optional[int] = None
    timings: Optional[Dict[str, Any]] = None

class RequestListResponse(BaseModel):
    requests: List[RequestResponse]
    total: int
    page: int
    page_size: int

class SaveToMockRequest(BaseModel):
    request_id: Optional[Union[int, str]] = None
    name: Optional[str] = None
    description: Optional[str] = None
    method: Optional[str] = None
    url_pattern: Optional[str] = None
    request_headers: Optional[Dict[str, Any]] = None
    request_body: Optional[Any] = None
    response_status: Optional[int] = Field(default=None, ge=100, le=599)
    response_headers: Optional[Dict[str, Any]] = None
    response_body: Optional[Any] = None
    delay_ms: int = 0
    is_enabled: bool = True

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key in ("id", "flow_id"):
            if "request_id" not in normalized and key in normalized:
                normalized["request_id"] = normalized[key]
        return normalized

    @field_validator("method")
    @classmethod
    def validate_method(cls, value: Optional[str]) -> Optional[str]:
        return _validate_http_method(value)


class ReplayRequest(BaseModel):
    timeout_seconds: int = 30
    method: Optional[str] = None
    url: Optional[str] = None
    headers: Optional[Dict[str, Any]] = None
    request_body: Optional[Any] = None

    @field_validator("method")
    @classmethod
    def validate_method(cls, value: Optional[str]) -> Optional[str]:
        return _validate_http_method(value)


class ComposeRequest(BaseModel):
    method: str = "GET"
    url: str
    headers: Optional[Dict[str, Any]] = None
    request_body: Optional[Any] = None
    timeout_seconds: int = 30

    @field_validator("method")
    @classmethod
    def validate_method(cls, value: Optional[str]) -> str:
        return _validate_http_method(value) or "GET"


_REPLAY_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "host",
}


def _body_to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _status_from_response_status(response_status: Optional[int], stored_status: Optional[str] = None) -> str:
    if response_status is None:
        return stored_status if stored_status in {"pending", "completed", "error"} else "pending"
    return "error" if response_status >= 400 else "completed"


def _request_model_to_dict(request: Request) -> Dict[str, Any]:
    payload = {
        "id": str(request.id),
        "project_id": request.project_id,
        "method": request.method,
        "url": request.url,
        "domain": request.domain,
        "path": request.path,
        "headers": request.headers or {},
        "request_body": request.request_body or "",
        "response_status": request.response_status,
        "response_headers": request.response_headers or {},
        "response_body": request.response_body or "",
        "response_time": request.response_time,
        "timestamp": request.created_at.timestamp(),
        "status": _status_from_response_status(request.response_status, request.status),
    }
    extra = request.extra if isinstance(request.extra, dict) else {}
    for field in REQUEST_EXTRA_FIELDS:
        if field in extra:
            payload[field] = extra[field]
    return payload


def _find_request_payload(db: Session, request_id: Union[int, str]) -> Optional[Dict[str, Any]]:
    request_key = str(request_id)
    live_request = proxy_service.request_index.get(request_key)
    if live_request:
        return dict(live_request)

    if request_key.isdigit():
        request = db.query(Request).filter(Request.id == int(request_key)).first()
        if request:
            return _request_model_to_dict(request)

    return None


def _headers_for_replay(headers: Any) -> Dict[str, str]:
    if not isinstance(headers, dict):
        return {}

    replay_headers: Dict[str, str] = {}
    for raw_name, raw_value in headers.items():
        name = str(raw_name or "").strip()
        if not name or name.lower() in _REPLAY_HOP_BY_HOP_HEADERS:
            continue
        if raw_value is None:
            continue
        if isinstance(raw_value, (list, tuple)):
            value = ", ".join(str(item) for item in raw_value)
        else:
            value = str(raw_value)
        replay_headers[name] = value
    return replay_headers


def _content_type_from_headers(headers: Dict[str, str]) -> str:
    for name, value in headers.items():
        if str(name).lower() == "content-type":
            return str(value or "").split(";", 1)[0].strip().lower()
    return ""


def _request_body_metadata(body: str, headers: Dict[str, str], truncated: bool = False) -> Dict[str, Any]:
    return {
        "request_body_kind": "text" if body else "",
        "request_content_type": _content_type_from_headers(headers),
        "request_body_size": len(body.encode("utf-8", errors="replace")),
        "request_body_truncated": bool(truncated),
    }


def _decode_response_text(response: httpx.Response) -> str:
    return _decode_response_text_with_metadata(response)[0]


def _decode_response_text_with_metadata(response: httpx.Response) -> Tuple[str, bool, int]:
    content = response.content or b""
    max_body_size = max(0, int(getattr(settings, "proxy_max_body_capture_size", 256 * 1024)))
    truncated = False
    original_size = len(content)
    if max_body_size and len(content) > max_body_size:
        content = content[:max_body_size]
        truncated = True

    encoding = response.encoding or "utf-8"
    try:
        text = content.decode(encoding, errors="replace")
    except LookupError:
        text = content.decode("utf-8", errors="replace")

    if truncated:
        text = f"{text}\n\n[已截断：仅抓取前 {max_body_size} / {original_size} bytes]"
    return text, truncated, original_size


def _response_body_payload_for_replay(response: httpx.Response, request_id: str) -> Dict[str, Any]:
    content_type = str(response.headers.get("Content-Type") or response.headers.get("content-type") or "")
    media_type = content_type.split(";", 1)[0].strip().lower()
    content = response.content or b""

    if media_type.startswith("image/"):
        payload: Dict[str, Any] = {
            "response_body": f"[图片响应：{media_type}, {len(content)} bytes]",
            "response_body_kind": "image",
            "response_content_type": media_type,
            "response_body_size": len(content),
            "response_body_truncated": False,
            "response_body_available": True,
            "__response_body_bytes": content,
        }
        max_preview_size = max(0, int(getattr(settings, "proxy_image_preview_max_size", 256 * 1024)))
        if not content:
            payload.update({
                "response_image_preview_skipped": True,
                "response_image_preview_reason": "图片响应内容为空",
            })
        elif max_preview_size and len(content) > max_preview_size:
            payload.update({
                "response_image_preview_skipped": True,
                "response_image_preview_reason": f"图片大小 {len(content)} bytes 超过预览上限 {max_preview_size} bytes",
            })
        else:
            payload["response_image_preview_url"] = proxy_service._store_image_preview(request_id, content, media_type)
        return payload

    if not proxy_service._is_text_like_media_type(media_type):
        if media_type or proxy_service._looks_like_binary_content(content):
            label = media_type or "application/octet-stream"
            return {
                "response_body": f"[二进制响应：{label}, {len(content)} bytes]",
                "response_body_kind": "binary",
                "response_content_type": label,
                "response_body_size": len(content),
                "response_body_truncated": False,
                "response_body_available": True,
                "__response_body_bytes": content,
            }

    response_text, response_truncated, response_size = _decode_response_text_with_metadata(response)
    return {
        "response_body": response_text,
        "response_body_kind": "text",
        "response_content_type": media_type,
        "response_body_size": response_size,
        "response_body_truncated": response_truncated,
        "response_body_available": False,
    }


def _build_replay_request_data(
    original: Dict[str, Any],
    request_id: str,
    replay_id: str,
    overrides: Optional[ReplayRequest] = None,
) -> Dict[str, Any]:
    original_url = str(original.get("url") or "").strip()
    url = str((overrides.url if overrides and overrides.url is not None else original_url) or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="仅支持重放完整的 http/https 绝对地址请求")

    method = str((overrides.method if overrides and overrides.method is not None else original.get("method")) or "GET").upper()
    has_body_override = bool(overrides and overrides.request_body is not None)
    if original.get("request_body_kind") == "binary" and not has_body_override:
        raise HTTPException(status_code=400, detail="二进制请求体需要显式覆盖 request_body 后才能重放")
    if original.get("request_body_truncated") and not has_body_override:
        raise HTTPException(status_code=400, detail="已截断的请求体需要显式覆盖 request_body 后才能重放")
    body_source = overrides.request_body if overrides and overrides.request_body is not None else original.get("request_body")
    headers_source = overrides.headers if overrides and overrides.headers is not None else (original.get("headers") or {})
    body = _body_to_text(body_source)
    headers = _headers_for_replay(headers_source)
    return {
        "id": replay_id,
        "project_id": original.get("project_id") or 1,
        "method": method,
        "url": url,
        "domain": parsed.hostname or str(original.get("domain") or parsed.netloc),
        "path": parsed.path or "/",
        "headers": headers,
        "request_body": body,
        "timestamp": time.time(),
        "status": "pending",
        "source": "replay",
        "replayed_from": str(original.get("id") or request_id),
        "replay_original_url": original_url,
        **_request_body_metadata(body, headers, False),
    }


def _build_compose_request_data(payload: ComposeRequest, request_id: str) -> Dict[str, Any]:
    url = str(payload.url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="仅支持发送完整的 http/https 绝对地址请求")

    method = str(payload.method or "GET").upper()
    headers = _headers_for_replay(payload.headers or {})
    body = _body_to_text(payload.request_body)
    return {
        "id": request_id,
        "project_id": 1,
        "method": method,
        "url": url,
        "domain": parsed.hostname or parsed.netloc,
        "path": parsed.path or "/",
        "headers": headers,
        "request_body": body,
        "timestamp": time.time(),
        "status": "pending",
        "source": "compose",
        **_request_body_metadata(body, headers, False),
    }


async def _send_and_record_synthetic_request(
    request_data: Dict[str, Any],
    timeout_seconds: int,
    failure_prefix: str,
) -> Dict[str, Any]:
    request_id = str(request_data["id"])
    started = time.perf_counter()

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=min(timeout_seconds, 10)),
            verify=False,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.request(
                request_data["method"],
                request_data["url"],
                headers=request_data["headers"],
                content=request_data["request_body"].encode("utf-8") if request_data["request_body"] else None,
            )

        duration_ms = int((time.perf_counter() - started) * 1000)
        response_data = {
            "id": request_id,
            "response_status": response.status_code,
            "response_headers": dict(response.headers),
            "response_time": duration_ms,
            "status": "error" if response.status_code >= 400 else "completed",
            **_response_body_payload_for_replay(response, request_id),
        }
        return proxy_service.append_synthetic_exchange(request_data, response_data)
    except Exception as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        error_message = str(exc) or exc.__class__.__name__
        error_body = f"{failure_prefix}: {error_message}"
        response_data = {
            "id": request_id,
            "response_status": None,
            "response_headers": {},
            "response_body": error_body,
            "response_time": duration_ms,
            "status": "error",
            "response_body_kind": "text",
            "response_body_size": len(error_body.encode("utf-8", errors="replace")),
            "response_body_truncated": False,
            "replay_error": error_message,
        }
        live_request = proxy_service.append_synthetic_exchange(request_data, response_data)
        raise HTTPException(
            status_code=502,
            detail={"message": f"{failure_prefix}: {error_message}", "request": live_request},
        )


def _save_mock_rule_from_payload(db: Session, payload: Dict[str, Any], data: SaveToMockRequest) -> MockRule:
    parsed = urlparse(str(payload.get("url") or ""))
    path = payload.get("path") or parsed.path or "/"
    body = data.response_body if data.response_body is not None else payload.get("response_body")
    request_body = data.request_body if data.request_body is not None else payload.get("request_body")

    mock_rule = MockRule(
        project_id=int(payload.get("project_id") or 1),
        name=data.name or f"Mock-{payload.get('method', 'GET')}-{path}",
        description=data.description,
        method=str(data.method or payload.get("method") or "GET").upper(),
        url_pattern=data.url_pattern or payload.get("url") or path,
        mock_type="response",
        mock_request_headers=data.request_headers if data.request_headers is not None else (payload.get("headers") or {}),
        mock_request_body=_body_to_text(request_body),
        original_request_headers=payload.get("headers") or {},
        original_request_body=_body_to_text(payload.get("request_body")),
        original_response_headers=payload.get("response_headers") or {},
        original_response_body=_body_to_text(payload.get("response_body")),
        mock_response_status=data.response_status or payload.get("response_status") or 200,
        mock_response_headers=(
            data.response_headers
            if data.response_headers is not None
            else (payload.get("response_headers") or {"Content-Type": "application/json"})
        ),
        mock_response_body=_body_to_text(body),
        delay_ms=max(0, int(data.delay_ms or 0)),
        is_enabled=1 if data.is_enabled else 0,
        source="monitor" if data.request_id is not None else "manual",
    )
    db.add(mock_rule)
    db.commit()
    db.refresh(mock_rule)
    return mock_rule

@router.get("/", response_model=RequestListResponse)
def get_requests(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    domain: Optional[str] = Query(None),
    method: Optional[str] = Query(None),
    status_code: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    db: Session = Depends(get_db)
):
    """获取请求列表"""
    try:
        # 构建查询条件（不需要用户认证）
        query = db.query(Request)
        
        if project_id:
            query = query.filter(Request.project_id == project_id)
        if domain:
            query = query.filter(Request.domain.contains(domain))
        if method:
            query = query.filter(Request.method == method.upper())
        if status_code:
            query = query.filter(Request.response_status == status_code)
        
        # 计算总数
        total = query.with_entities(func.count(Request.id)).scalar()
        
        # 分页查询
        offset = (page - 1) * page_size
        requests = query.order_by(Request.created_at.desc()).offset(offset).limit(page_size).all()
        
        # 转换为响应格式
        request_list = []
        for req in requests:
            request_list.append(RequestResponse(**_request_model_to_dict(req)))
        
        return RequestListResponse(
            requests=request_list,
            total=total,
            page=page,
            page_size=page_size
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取请求列表失败：{str(e)}")

@router.get("/live")
async def get_live_requests(limit: int = Query(500, ge=1, le=1000)):
    """获取实时请求列表（从内存中，服务端限制数量避免大包卡死）"""
    try:
        requests = proxy_service.get_requests(limit)
        return {
            "requests": requests,
            "total": len(requests),
            "proxy_running": proxy_service.is_running
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取实时请求失败：{str(e)}")

@router.get("/live/{request_id}/image-preview")
async def get_live_image_preview(request_id: str):
    """按需读取图片响应预览，避免把 base64 大图塞进 WebSocket 消息。"""
    preview = proxy_service.get_image_preview(request_id)
    if not preview:
        raise HTTPException(status_code=404, detail="未找到图片预览")
    return Response(
        content=preview.get("content") or b"",
        media_type=preview.get("media_type") or "application/octet-stream",
        headers={"Cache-Control": "no-store"},
    )

def _build_request_stats(db: Session):
    total_requests = db.query(Request).count()
    completed_requests = db.query(Request).filter(
        Request.response_status.isnot(None),
        Request.response_status < 400
    ).count()
    error_requests = db.query(Request).filter(
        or_(
            Request.response_status >= 400,
            and_(Request.response_status.is_(None), Request.status == "error"),
        )
    ).count()
    pending_requests = total_requests - completed_requests - error_requests

    status_stats = db.query(
        Request.response_status,
        func.count(Request.id)
    ).filter(Request.response_status.isnot(None)).group_by(Request.response_status).all()

    method_stats = db.query(
        Request.method,
        func.count(Request.id)
    ).group_by(Request.method).all()

    domain_stats = db.query(
        Request.domain,
        func.count(Request.id)
    ).group_by(Request.domain).order_by(func.count(Request.id).desc()).limit(10).all()

    return {
        "total_requests": total_requests,
        "completed_requests": completed_requests,
        "pending_requests": pending_requests,
        "error_requests": error_requests,
        "status_code_stats": [{"status": status, "count": count} for status, count in status_stats],
        "method_stats": [{"method": method, "count": count} for method, count in method_stats],
        "top_domains": [{"domain": domain, "count": count} for domain, count in domain_stats]
    }

@router.get("/stats/summary")
async def get_request_stats(db: Session = Depends(get_db)):
    """获取请求统计信息"""
    try:
        return _build_request_stats(db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取请求统计失败：{str(e)}")

@router.post("/save-to-mock")
async def save_request_to_mock(payload: SaveToMockRequest, db: Session = Depends(get_db)):
    """旧版监控详情保存 Mock 入口，兼容实时 flow id 和数据库请求 id。"""
    try:
        request_payload = None
        if payload.request_id is not None:
            request_payload = _find_request_payload(db, payload.request_id)
            if not request_payload:
                raise HTTPException(status_code=404, detail="未找到请求")
        else:
            if not payload.method or not payload.url_pattern:
                raise HTTPException(status_code=400, detail="缺少必填参数：method 和 url_pattern")
            parsed = urlparse(payload.url_pattern)
            request_payload = {
                "project_id": 1,
                "method": payload.method,
                "url": payload.url_pattern,
                "domain": parsed.hostname or "",
                "path": parsed.path or payload.url_pattern,
                "headers": payload.request_headers or {},
                "request_body": _body_to_text(payload.request_body),
                "response_status": payload.response_status,
                "response_headers": payload.response_headers or {},
                "response_body": _body_to_text(payload.response_body),
                "status": _status_from_response_status(payload.response_status),
            }

        return _save_mock_rule_from_payload(db, request_payload, payload)
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"保存请求到 Mock 失败：{str(e)}")


@router.post("/compose")
async def compose_request(payload: ComposeRequest):
    """从监控页手工构造并发送一个请求，结果写入实时列表。"""
    request_id = f"compose-{uuid4().hex}"
    request_data = _build_compose_request_data(payload, request_id)
    timeout_seconds = max(3, min(int(payload.timeout_seconds or 30), 120))
    live_request = await _send_and_record_synthetic_request(request_data, timeout_seconds, "请求发送失败")
    return {"success": True, "request": live_request}


@router.post("/{request_id}/replay")
async def replay_request(
    request_id: str,
    payload: Optional[ReplayRequest] = None,
    db: Session = Depends(get_db),
):
    """按当前抓包详情重发一次请求，并把重发结果写回实时列表。"""
    original = _find_request_payload(db, request_id)
    if not original:
        raise HTTPException(status_code=404, detail="未找到请求")

    replay_options = payload or ReplayRequest()
    replay_id = f"replay-{uuid4().hex}"
    request_data = _build_replay_request_data(original, request_id, replay_id, replay_options)
    timeout_seconds = max(3, min(int(replay_options.timeout_seconds or 30), 120))
    live_request = await _send_and_record_synthetic_request(request_data, timeout_seconds, "请求重放失败")
    return {"success": True, "request": live_request}

@router.get("/{request_id}")
async def get_request_detail(request_id: str, db: Session = Depends(get_db)):
    """获取请求详情"""
    try:
        live_request = proxy_service.request_index.get(str(request_id))
        if live_request:
            return proxy_service.get_full_live_payload(live_request)

        if not str(request_id).isdigit():
            raise HTTPException(status_code=404, detail="未找到请求")

        request = db.query(Request).filter(Request.id == int(request_id)).first()
        if not request:
            raise HTTPException(status_code=404, detail="未找到请求")
        
        return RequestResponse(**_request_model_to_dict(request))
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取请求详情失败：{str(e)}")


@router.get("/{request_id}/body/{body_type}")
async def download_request_body(
    request_id: str,
    body_type: Literal["request", "response"],
    db: Session = Depends(get_db),
):
    """按需下载已捕获的二进制实体正文，不将占位文本当作原始文件。"""
    live_request = proxy_service.request_index.get(request_id)
    payload = live_request or {}
    content = payload.get(f"__{body_type}_body_bytes")
    if content is None:
        db_id = payload.get("__db_id") or (int(request_id) if request_id.isdigit() else None)
        stored = db.query(Request).filter(Request.id == db_id).first() if db_id is not None else None
        if stored is not None:
            content = getattr(stored, f"{body_type}_body_binary")
            payload = _request_model_to_dict(stored)
    if content is None:
        raise HTTPException(status_code=404, detail="未保存该正文的原始字节，请重新抓包后保存")

    media_type = payload.get(f"{body_type}_content_type") or "application/octet-stream"
    filename = unquote(urlparse(str(payload.get("url") or "")).path.rsplit("/", 1)[-1])
    filename = filename.replace("/", "_").replace("\\", "_").replace("\r", "").replace("\n", "")
    filename = filename or f"{body_type}-body"
    if "." not in filename:
        filename += mimetypes.guess_extension(media_type) or ".bin"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f"attachment; filename=\"{body_type}-body.bin\"; filename*=UTF-8''{quote(filename, safe='')}",
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.delete("/")
async def clear_requests(db: Session = Depends(get_db)):
    """清空请求列表"""
    try:
        deleted_count = clear_captured_requests(db)
        # Both transports acknowledge the same operation; clients must not clear
        # newly captured traffic again when the slower acknowledgement arrives.
        payload = {"message": "请求已清空", "deleted": deleted_count, "clear_id": uuid4().hex}
        await websocket_manager.broadcast({
            "type": "requests_cleared",
            **payload,
        })
        return payload
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"清空请求失败：{str(e)}")
