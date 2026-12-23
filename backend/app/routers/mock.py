from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc
from typing import List, Optional, Dict, Any, Literal, Union
from app.models.database import get_db
from app.models.mock_rule import MockRule
from app.services.ai_mock_service import AIMockService
from app.services.ai_test_data_service import AITestDataService
from pydantic import BaseModel, Field, field_validator, model_validator
import json
import re
import shlex
from datetime import datetime
from urllib.parse import quote, urlparse

router = APIRouter(prefix="/api/mock", tags=["mock"])

_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}

_LEGACY_RULE_FIELD_ALIASES = {
    "request_headers": "mock_request_headers",
    "request_params": "mock_request_params",
    "request_body": "mock_request_body",
    "response_status": "mock_response_status",
    "status_code": "mock_response_status",
    "response_headers": "mock_response_headers",
    "response_params": "mock_response_params",
    "response_body": "mock_response_body",
    "enabled": "is_enabled",
}


def _body_to_text(value: Any) -> Optional[str]:
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _normalize_legacy_rule_payload(data: Any) -> Any:
    """兼容旧 Mock 表单的字段名，同时保留新字段优先级。"""
    if not isinstance(data, dict):
        return data

    normalized = dict(data)
    for legacy_key, new_key in _LEGACY_RULE_FIELD_ALIASES.items():
        if new_key not in normalized and legacy_key in normalized:
            normalized[new_key] = normalized[legacy_key]

    status_value = normalized.get("status")
    if "is_enabled" not in normalized and isinstance(status_value, str):
        lowered = status_value.strip().lower()
        if lowered in {"enabled", "enable", "active", "1", "true"}:
            normalized["is_enabled"] = True
        elif lowered in {"disabled", "disable", "inactive", "0", "false"}:
            normalized["is_enabled"] = False

    for body_field in (
        "mock_request_body",
        "mock_response_body",
        "original_request_body",
        "original_response_body",
    ):
        if body_field in normalized:
            normalized[body_field] = _body_to_text(normalized[body_field])

    return normalized


# ===== Pydantic 模型定义 =====

class MockRuleCreate(BaseModel):
    """创建 Mock 规则"""
    project_id: int = Field(default=1, ge=1)
    name: str = Field(min_length=1, max_length=100, description="规则名称，1-100个字符")
    description: Optional[str] = Field(default=None, max_length=500)
    method: str = Field(description="HTTP 方法")
    url_pattern: str = Field(min_length=1, max_length=2048, description="URL 匹配模式，最长 2048 字符")

    # Mock 类型控制
    mock_type: str = Field(default="response", description="request/response/both")

    # 请求 Mock 配置
    mock_request_headers: Optional[Dict[str, Any]] = None
    mock_request_params: Optional[Dict[str, Any]] = None
    mock_request_body: Optional[str] = None

    # 响应 Mock 配置
    mock_response_status: int = Field(default=200, ge=100, le=599, description="HTTP 响应码 100-599")
    mock_response_headers: Optional[Dict[str, Any]] = None
    mock_response_params: Optional[Dict[str, Any]] = None
    mock_response_body: Optional[str] = None

    # 原始请求信息
    original_request_headers: Optional[Dict[str, Any]] = None
    original_request_body: Optional[str] = None
    original_response_headers: Optional[Dict[str, Any]] = None
    original_response_body: Optional[str] = None

    # 高级配置
    delay_ms: int = Field(default=0, ge=0, le=30000, description="延迟毫秒数，0-30000")
    priority: int = Field(default=0, ge=0, le=9999)
    source: str = Field(default="manual", description="manual/monitor/curl/ai")
    is_enabled: bool = True

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_fields(cls, data: Any) -> Any:
        return _normalize_legacy_rule_payload(data)

    @field_validator('method')
    @classmethod
    def validate_method(cls, v: str) -> str:
        upper = v.strip().upper()
        if upper not in _ALLOWED_METHODS:
            raise ValueError(f'HTTP 方法必须是 {"/".join(sorted(_ALLOWED_METHODS))} 之一')
        return upper

    @field_validator('mock_type')
    @classmethod
    def validate_mock_type(cls, v: str) -> str:
        allowed = {'request', 'response', 'both'}
        if v not in allowed:
            raise ValueError(f'mock_type 必须是 {allowed} 之一')
        return v

    @field_validator('url_pattern')
    @classmethod
    def validate_url_pattern(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError('url_pattern 不能为空')
        return v


class MockRuleUpdate(BaseModel):
    """更新 Mock 规则"""
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    method: Optional[str] = None
    url_pattern: Optional[str] = Field(default=None, min_length=1, max_length=2048)

    # Mock 类型控制
    mock_type: Optional[str] = None

    # 请求 Mock 配置
    mock_request_headers: Optional[Dict[str, Any]] = None
    mock_request_params: Optional[Dict[str, Any]] = None
    mock_request_body: Optional[str] = None

    # 响应 Mock 配置
    mock_response_status: Optional[int] = Field(default=None, ge=100, le=599)
    mock_response_headers: Optional[Dict[str, Any]] = None
    mock_response_params: Optional[Dict[str, Any]] = None
    mock_response_body: Optional[str] = None

    # 高级配置
    delay_ms: Optional[int] = Field(default=None, ge=0, le=30000)
    priority: Optional[int] = Field(default=None, ge=0, le=9999)
    is_enabled: Optional[bool] = None

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_fields(cls, data: Any) -> Any:
        return _normalize_legacy_rule_payload(data)

    @field_validator('method')
    @classmethod
    def validate_method(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        upper = v.strip().upper()
        if upper not in _ALLOWED_METHODS:
            raise ValueError(f'HTTP 方法必须是 {"/".join(sorted(_ALLOWED_METHODS))} 之一')
        return upper

    @field_validator('mock_type')
    @classmethod
    def validate_mock_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        allowed = {'request', 'response', 'both'}
        if v not in allowed:
            raise ValueError(f'mock_type 必须是 {allowed} 之一')
        return v

class MockRuleResponse(BaseModel):
    """Mock 规则响应"""
    id: int
    project_id: int
    name: str
    description: Optional[str]
    method: str
    url_pattern: str
    
    # Mock 类型控制
    mock_type: str = "response"  # request/response/both
    
    # 请求 Mock 配置
    mock_request_headers: Optional[Dict[str, Any]]
    mock_request_params: Optional[Dict[str, Any]]
    mock_request_body: Optional[str]
    
    # 响应 Mock 配置
    mock_response_status: int
    mock_response_headers: Optional[Dict[str, Any]]
    mock_response_params: Optional[Dict[str, Any]]
    mock_response_body: Optional[str]
    
    # 原始请求信息
    original_request_headers: Optional[Dict[str, Any]]
    original_request_body: Optional[str]
    original_response_headers: Optional[Dict[str, Any]]
    original_response_body: Optional[str]
    
    # 高级配置
    delay_ms: int
    priority: int
    source: str
    is_enabled: bool
    
    # 统计信息
    hit_count: int
    last_hit_at: Optional[datetime]
    
    # 时间戳
    created_at: datetime
    updated_at: datetime

class CurlImportRequest(BaseModel):
    """cURL 导入请求"""
    curl_command: str
    name: Optional[str] = None
    description: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_command_fields(cls, data: Any) -> Any:
        if isinstance(data, dict) and "curl_command" not in data:
            data = dict(data)
            for legacy_key in ("curl", "command"):
                if legacy_key in data:
                    data["curl_command"] = data[legacy_key]
                    break
        return data

    @field_validator("curl_command")
    @classmethod
    def validate_curl_command(cls, v: str) -> str:
        command = v.strip()
        if not command:
            raise ValueError("cURL 命令不能为空")
        return command

from app.services.ai_selection import AISelection, selection_dependency
from app.routers.ai import verify_local_origin


class AIGenerateRequest(AISelection):
    """AI 生成请求"""
    rule_id: Optional[int] = None
    description: str
    generate_type: Literal["request_params", "response_params", "both"]
    provider_id: Optional[int] = None
    preview_only: bool = False  # Legacy clients keep their explicit update semantics.

class StandaloneAIGenerateRequest(AISelection):
    """独立 AI 生成请求，兼容接口管理和旧 Mock 生成入口。"""
    description: str = Field(min_length=1, max_length=3000)
    data_type: Literal["request", "response"] = "response"
    method: str = "GET"
    url_pattern: str = ""
    complexity: str = "medium"
    data_size: str = "single"
    include_fields: Optional[str] = None
    special_requirements: Optional[str] = None
    data_format: str = "json"
    encoding: str = "utf-8"
    locale: str = "zh-CN"
    interface_info: Optional[Dict[str, Any]] = None
    provider_id: Optional[int] = None

class BatchOperationRequest(BaseModel):
    """批量操作请求"""
    rule_ids: List[int]
    operation: str  # "enable" | "disable" | "delete"

class MonitorRuleCreateRequest(BaseModel):
    """从监控记录创建 Mock 规则"""
    request_id: Union[int, str] = Field(description="数据库请求 ID 或实时抓包 flow id")
    name: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)

class MockRuleListResponse(BaseModel):
    """Mock 规则列表响应"""
    data: List[MockRuleResponse]
    total: int
    page: int
    size: int

# ===== API 端点 =====

@router.get("/rules", response_model=MockRuleListResponse)
async def get_mock_rules(
    project_id: int = Query(1, description="项目ID"),
    method: Optional[str] = Query(None, description="请求方法筛选"),
    enabled: Optional[bool] = Query(None, description="启用状态筛选"),
    source: Optional[str] = Query(None, description="来源筛选"),
    search: Optional[str] = Query(None, description="搜索关键词"),
    page: int = Query(1, ge=1, description="页码"),
    size: int = Query(20, ge=1, le=100, description="每页数量"),
    db: Session = Depends(get_db)
):
    """获取 Mock 规则列表"""
    try:
        query = db.query(MockRule).filter(MockRule.project_id == project_id)
        
        # 应用筛选条件
        if method:
            query = query.filter(MockRule.method == method)
        if enabled is not None:
            query = query.filter(MockRule.is_enabled == (1 if enabled else 0))
        if source:
            query = query.filter(MockRule.source == source)
        if search:
            query = query.filter(
                or_(
                    MockRule.name.contains(search),
                    MockRule.url_pattern.contains(search),
                    MockRule.description.contains(search)
                )
            )
        
        # 排序和分页
        total = query.count()
        rules = query.order_by(desc(MockRule.priority), desc(MockRule.updated_at))\
                    .offset((page - 1) * size)\
                    .limit(size)\
                    .all()
        
        return {
            "data": rules,
            "total": total,
            "page": page,
            "size": size
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取 Mock 规则失败: {str(e)}")

@router.get("/rules/{rule_id}", response_model=MockRuleResponse)
async def get_mock_rule(rule_id: int, db: Session = Depends(get_db)):
    """获取单个 Mock 规则"""
    rule = db.query(MockRule).filter(MockRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Mock 规则不存在")
    return rule

@router.post("/rules", response_model=MockRuleResponse)
async def create_mock_rule(rule: MockRuleCreate, db: Session = Depends(get_db)):
    """创建 Mock 规则"""
    try:
        rule_data = rule.model_dump() if hasattr(rule, "model_dump") else rule.dict()
        db_rule = MockRule(**rule_data)
        db.add(db_rule)
        db.commit()
        db.refresh(db_rule)
        return db_rule
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"创建 Mock 规则失败: {str(e)}")

@router.put("/rules/{rule_id}", response_model=MockRuleResponse)
async def update_mock_rule(rule_id: int, rule: MockRuleUpdate, db: Session = Depends(get_db)):
    """更新 Mock 规则"""
    try:
        db_rule = db.query(MockRule).filter(MockRule.id == rule_id).first()
        if not db_rule:
            raise HTTPException(status_code=404, detail="Mock 规则不存在")
        
        # 更新字段
        rule_data = rule.model_dump(exclude_unset=True) if hasattr(rule, "model_dump") else rule.dict(exclude_unset=True)
        for field, value in rule_data.items():
            setattr(db_rule, field, value)
        
        db.commit()
        db.refresh(db_rule)
        return db_rule
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"更新 Mock 规则失败: {str(e)}")

@router.delete("/rules/{rule_id}")
async def delete_mock_rule(rule_id: int, db: Session = Depends(get_db)):
    """删除 Mock 规则"""
    try:
        db_rule = db.query(MockRule).filter(MockRule.id == rule_id).first()
        if not db_rule:
            raise HTTPException(status_code=404, detail="Mock 规则不存在")
        
        db.delete(db_rule)
        db.commit()
        return {"message": "Mock 规则删除成功"}
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"删除 Mock 规则失败: {str(e)}")

@router.post("/rules/batch")
async def batch_operation(request: BatchOperationRequest, db: Session = Depends(get_db)):
    """批量操作 Mock 规则"""
    try:
        rules = db.query(MockRule).filter(MockRule.id.in_(request.rule_ids)).all()
        if not rules:
            raise HTTPException(status_code=404, detail="未找到指定的 Mock 规则")
        
        if request.operation == "enable":
            for rule in rules:
                rule.is_enabled = 1
        elif request.operation == "disable":
            for rule in rules:
                rule.is_enabled = 0
        elif request.operation == "delete":
            for rule in rules:
                db.delete(rule)
        else:
            raise HTTPException(status_code=400, detail="不支持的操作类型")
        
        db.commit()
        return {"message": f"批量{request.operation}操作成功", "affected_count": len(rules)}
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"批量操作失败: {str(e)}")

@router.post("/rules/from-monitor")
async def create_rule_from_monitor(
    payload: Optional[MonitorRuleCreateRequest] = Body(default=None),
    request_id: Optional[Union[int, str]] = Query(default=None),
    name: Optional[str] = Query(default=None),
    description: Optional[str] = Query(default=None),
    db: Session = Depends(get_db)
):
    """从请求监控创建 Mock 规则"""
    try:
        if payload is None:
            if request_id is None:
                raise HTTPException(status_code=422, detail="request_id is required")
            payload = MonitorRuleCreateRequest(request_id=request_id, name=name, description=description)

        request_payload = _get_monitor_request_payload(db, payload.request_id)
        if not request_payload:
            raise HTTPException(status_code=404, detail="请求记录不存在")
        
        mock_rule = MockRule(
            project_id=int(request_payload.get("project_id") or 1),
            name=payload.name or f"Mock-{request_payload['method']}-{request_payload['path']}",
            description=payload.description,
            method=request_payload["method"],
            url_pattern=request_payload.get("url") or request_payload["path"],
            mock_type="response",
            original_request_headers=request_payload.get("headers"),
            original_request_body=request_payload.get("request_body"),
            original_response_headers=request_payload.get("response_headers"),
            original_response_body=request_payload.get("response_body"),
            mock_response_status=request_payload.get("response_status") or 200,
            mock_response_headers=request_payload.get("response_headers"),
            mock_response_body=request_payload.get("response_body"),
            is_enabled=True,
            source="monitor"
        )
        
        db.add(mock_rule)
        db.commit()
        db.refresh(mock_rule)
        
        return mock_rule
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"从监控创建 Mock 规则失败: {str(e)}")


def _get_monitor_request_payload(db: Session, request_id: Union[int, str]) -> Optional[Dict[str, Any]]:
    from app.models.request import Request
    from app.services.proxy_service import proxy_service

    request_key = str(request_id)
    if request_key.isdigit():
        request_record = db.query(Request).filter(Request.id == int(request_key)).first()
        if request_record:
            return {
                "project_id": request_record.project_id,
                "method": request_record.method,
                "url": request_record.url,
                "domain": request_record.domain,
                "path": request_record.path,
                "headers": request_record.headers or {},
                "request_body": request_record.request_body or "",
                "response_status": request_record.response_status,
                "response_headers": request_record.response_headers or {},
                "response_body": request_record.response_body or "",
                "response_time": request_record.response_time,
                "status": request_record.status,
            }

    live_request = proxy_service.request_index.get(request_key)
    if not live_request:
        return None

    path = live_request.get("path")
    if not path and live_request.get("url"):
        path = urlparse(str(live_request["url"])).path or "/"

    return {
        "project_id": live_request.get("project_id") or 1,
        "method": str(live_request.get("method") or "GET").upper(),
        "url": live_request.get("url") or path or "/",
        "domain": live_request.get("domain") or "",
        "path": path or "/",
        "headers": live_request.get("headers") or {},
        "request_body": live_request.get("request_body") or "",
        "response_status": live_request.get("response_status"),
        "response_headers": live_request.get("response_headers") or {},
        "response_body": live_request.get("response_body") or "",
        "response_time": live_request.get("response_time"),
        "status": live_request.get("status") or "pending",
    }

@router.post("/rules/from-curl")
async def create_rule_from_curl(request: CurlImportRequest, db: Session = Depends(get_db)):
    """从 cURL 命令创建 Mock 规则"""
    try:
        # 解析 cURL 命令。
        curl_data = parse_curl_command(request.curl_command)
        
        # 使用完整 URL（包含域名），自动忽略查询参数。
        url_pattern = curl_data.get("url") or curl_data["path"]
        
        # 创建 Mock 规则。
        mock_rule = MockRule(
            name=request.name or f"Mock - {curl_data['method']} {curl_data['path']}",
            description=request.description or f"从 cURL 导入的 {curl_data['method']} 请求",
            method=curl_data["method"],
            url_pattern=url_pattern,  # 使用完整 URL
            mock_request_headers=curl_data.get("headers"),
            mock_request_body=curl_data.get("body"),
            mock_response_status=200,
            mock_response_headers={"Content-Type": "application/json"},
            mock_response_body='{"message": "模拟响应"}',
            source="curl"
        )
        
        db.add(mock_rule)
        db.commit()
        db.refresh(mock_rule)
        
        return mock_rule
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"从 cURL 创建 Mock 规则失败: {str(e)}")

@router.post("/ai-generate", dependencies=[Depends(verify_local_origin), Depends(selection_dependency)])
async def ai_generate_standalone_mock_data(request: StandaloneAIGenerateRequest):
    """独立 AI 生成 Mock 请求/响应数据，供接口管理和旧生成组件复用。"""
    try:
        ai_service = AIMockService()
        method = (request.method or "GET").upper()
        url_pattern = request.url_pattern or ""
        if request.interface_info:
            method = str(request.interface_info.get("method") or method).upper()
            url_pattern = url_pattern or str(request.interface_info.get("url") or request.interface_info.get("path") or "")

        description = request.description
        complexity_map = {"simple": "简单结构", "medium": "中等复杂度", "complex": "复杂嵌套结构"}
        data_size_map = {"single": "单条数据", "list": "数据列表", "page": "分页数据"}
        description += f"\n要求：{complexity_map.get(request.complexity, '中等复杂度')}，{data_size_map.get(request.data_size, '单条数据')}"
        if request.include_fields:
            description += f"\n必须包含字段：{request.include_fields}"
        if request.special_requirements:
            description += f"\n特殊要求：{request.special_requirements}"

        data = await ai_service.generate_mock_data(
            description=description,
            data_type=request.data_type,
            method=method,
            url_pattern=url_pattern,
            provider_id=request.provider_id,
        )
        return {"success": True, "data": data}
    except HTTPException as exc:
        return {"success": False, "error": exc.detail}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/ai-capabilities")
async def get_mock_ai_capabilities():
    """Allow new clients to reject destructive legacy generation before submitting anything."""
    return {"success": True, "data": {"preview_only": True, "model_selection": True}}


@router.post("/rules/{rule_id}/ai-generate", dependencies=[Depends(verify_local_origin), Depends(selection_dependency)])
async def ai_generate_mock_data(rule_id: int, request: AIGenerateRequest, db: Session = Depends(get_db)):
    """AI 生成 Mock 数据"""
    try:
        # 获取 Mock 规则。
        rule = db.query(MockRule).filter(MockRule.id == rule_id).first()
        if not rule:
            raise HTTPException(status_code=404, detail="Mock 规则不存在")
        
        ai_service = AIMockService()
        updates = {}
        generations = []
        # Build a proposal without touching the ORM row, even if the second generation fails.
        # 根据生成类型调用 AI 服务。
        if request.generate_type in ["request_params", "both"]:
            request_data = await ai_service.generate_mock_data(
                description=request.description,
                data_type="request",
                method=rule.method,
                url_pattern=rule.url_pattern,
                provider_id=request.provider_id
            )
            generations.append(request_data.get("generation") or {"source": "unknown"})
            # 更新请求参数
            updates["mock_request_params"] = request_data.get("body", {})
            if "headers" in request_data:
                updates["mock_request_headers"] = request_data["headers"]
        
        if request.generate_type in ["response_params", "both"]:
            response_data = await ai_service.generate_mock_data(
                description=request.description,
                data_type="response",
                method=rule.method,
                url_pattern=rule.url_pattern,
                provider_id=request.provider_id
            )
            generations.append(response_data.get("generation") or {"source": "unknown"})
            # 更新响应参数
            updates["mock_response_params"] = response_data.get("body", {})
            updates["mock_response_body"] = json.dumps(response_data.get("body", {}), ensure_ascii=False, indent=2)
            if "headers" in response_data:
                updates["mock_response_headers"] = response_data["headers"]
            if "status_code" in response_data:
                updates["mock_response_status"] = response_data["status_code"]

        if request.preview_only:
            return {"preview_only": True, "id": rule.id, "generations": generations, **updates}
        for key, value in updates.items():
            setattr(rule, key, value)
        db.commit()
        db.refresh(rule)
        return rule
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"AI 生成 Mock 数据失败: {str(e)}")

@router.get("/stats")
async def get_mock_stats(project_id: int = Query(1), db: Session = Depends(get_db)):
    """获取Mock统计信息"""
    try:
        total = db.query(MockRule).filter(MockRule.project_id == project_id).count()
        enabled = db.query(MockRule).filter(
            and_(MockRule.project_id == project_id, MockRule.is_enabled == 1)
        ).count()
        
        # 按来源统计
        from sqlalchemy import func
        sources = db.query(MockRule.source, func.count(MockRule.id))\
                   .filter(MockRule.project_id == project_id)\
                   .group_by(MockRule.source)\
                   .all()
        
        # 计算总命中数
        total_hits = db.query(func.sum(MockRule.hit_count))\
                      .filter(MockRule.project_id == project_id)\
                      .scalar() or 0
        
        return {
            "total": total,
            "enabled": enabled,
            "disabled": total - enabled,
            "sources": dict(sources),
            "total_hits": total_hits
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取统计信息失败: {str(e)}")

# ===== 辅助函数 =====

def _encode_data_urlencode_part(value: str) -> str:
    if value.startswith("="):
        return quote(value[1:], safe="")
    if "=" in value:
        name, content = value.split("=", 1)
        return f"{name}={quote(content, safe='')}"
    return quote(value, safe="")


_CURL_HEADER_VALUE_OPTIONS = {
    "-b": "Cookie",
    "--cookie": "Cookie",
    "-A": "User-Agent",
    "--user-agent": "User-Agent",
    "-e": "Referer",
    "--referer": "Referer",
    "--referrer": "Referer",
}


def parse_curl_command(curl_command: str) -> Dict[str, Any]:
    """解析 cURL 命令"""
    try:
        tokens = shlex.split(curl_command.strip())
        if not tokens:
            raise ValueError("cURL 命令为空")
        if tokens[0] == "curl":
            tokens = tokens[1:]

        url = ""
        method = ""
        headers = {}
        body_parts: List[str] = []

        def next_value(index: int, option: str) -> tuple[str, int]:
            if index + 1 >= len(tokens):
                raise ValueError(f"{option} 缺少参数")
            return tokens[index + 1], index + 2

        i = 0
        while i < len(tokens):
            token = tokens[i]
            if token in {"-X", "--request"}:
                value, i = next_value(i, token)
                method = value.upper()
                continue
            if token.startswith("--request="):
                method = token.split("=", 1)[1].upper()
                i += 1
                continue
            if token.startswith("-X") and token != "-X":
                method = token[2:].upper()
                i += 1
                continue

            if token in {"-H", "--header"}:
                value, i = next_value(i, token)
                if ":" in value:
                    key, val = value.split(":", 1)
                    headers[key.strip()] = val.strip()
                continue
            if token.startswith("--header="):
                value = token.split("=", 1)[1]
                if ":" in value:
                    key, val = value.split(":", 1)
                    headers[key.strip()] = val.strip()
                i += 1
                continue
            if token.startswith("-H") and token != "-H":
                value = token[2:]
                if ":" in value:
                    key, val = value.split(":", 1)
                    headers[key.strip()] = val.strip()
                i += 1
                continue

            if token in {"-d", "--data", "--data-raw", "--data-binary", "--data-ascii"}:
                value, i = next_value(i, token)
                body_parts.append(value)
                continue
            if token == "--data-urlencode":
                value, i = next_value(i, token)
                body_parts.append(_encode_data_urlencode_part(value))
                continue
            if any(token.startswith(prefix + "=") for prefix in ("--data", "--data-raw", "--data-binary", "--data-ascii")):
                body_parts.append(token.split("=", 1)[1])
                i += 1
                continue
            if token.startswith("--data-urlencode="):
                body_parts.append(_encode_data_urlencode_part(token.split("=", 1)[1]))
                i += 1
                continue
            if token.startswith("-d") and token != "-d":
                body_parts.append(token[2:])
                i += 1
                continue

            if token.startswith("--url="):
                if not url:
                    url = token.split("=", 1)[1]
                i += 1
                continue

            if token in _CURL_HEADER_VALUE_OPTIONS:
                value, i = next_value(i, token)
                headers[_CURL_HEADER_VALUE_OPTIONS[token]] = value
                continue
            matched_header_option = next(
                (
                    option
                    for option in ("--cookie", "--user-agent", "--referer", "--referrer")
                    if token.startswith(option + "=")
                ),
                None,
            )
            if matched_header_option:
                headers[_CURL_HEADER_VALUE_OPTIONS[matched_header_option]] = token.split("=", 1)[1]
                i += 1
                continue
            if token.startswith("-b") and token != "-b" and not token.startswith("--"):
                headers["Cookie"] = token[2:]
                i += 1
                continue
            if token.startswith("-A") and token != "-A" and not token.startswith("--"):
                headers["User-Agent"] = token[2:]
                i += 1
                continue
            if token.startswith("-e") and token != "-e" and not token.startswith("--"):
                headers["Referer"] = token[2:]
                i += 1
                continue

            if token.startswith("-"):
                # 跳过与 Mock 规则无关的 curl 参数；常见无值参数和少量有值参数兼容处理。
                if token in {"--url", "--connect-to", "--resolve", "--user", "-u", "--proxy", "-x", "--cookie-jar", "-c"}:
                    value, i = next_value(i, token)
                    if token == "--url" and not url:
                        url = value
                    continue
                i += 1
                continue

            if not url:
                url = token
            i += 1

        if not url:
            raise ValueError("无法解析URL")

        if not re.match(r"^https?://", url, flags=re.IGNORECASE):
            url = f"https://{url}"

        parsed_url = urlparse(url)
        if not parsed_url.netloc:
            raise ValueError("URL 缺少域名")
        path = parsed_url.path or "/"
        base_url = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
        body = "&".join(body_parts) if len(body_parts) > 1 else (body_parts[0] if body_parts else None)
        if not method:
            method = "POST" if body is not None else "GET"
        
        return {
            "method": method.upper(),
            "url": base_url,  # 完整 URL（不含查询参数）
            "path": path,     # 仅路径部分
            "headers": headers if headers else None,
            "body": body
        }
        
    except Exception as e:
        raise ValueError(f"cURL 命令解析失败: {str(e)}")

# ===== AI 测试数据生成接口 =====

class TestDataGenerateRequest(BaseModel):
    """AI 生成测试数据请求"""
    description: str
    data_type: Literal["request", "response"] = "response"
    method: str = "GET"
    url_pattern: str = ""
    existing_fields: Optional[Dict[str, Any]] = None
    provider_id: Optional[int] = None

class TestDataGenerateResponse(BaseModel):
    """AI 生成测试数据响应"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

@router.post("/ai-generate-test-data", response_model=TestDataGenerateResponse)
async def ai_generate_test_data(request: TestDataGenerateRequest):
    """AI 生成测试数据 - 支持多种测试场景"""
    try:
        ai_service = AITestDataService()
        
        test_scenarios = await ai_service.generate_test_scenarios(
            description=request.description,
            data_type=request.data_type,
            method=request.method,
            url_pattern=request.url_pattern,
            existing_fields=request.existing_fields,
            provider_id=request.provider_id
        )
        
        return TestDataGenerateResponse(
            success=True,
            data=test_scenarios
        )
        
    except HTTPException:
        raise
    except Exception as e:
        return TestDataGenerateResponse(
            success=False,
            error=str(e)
        )

@router.post("/rules/{rule_id}/ai-generate-test-data", response_model=TestDataGenerateResponse)
async def ai_generate_test_data_for_rule(
    rule_id: int, 
    request: TestDataGenerateRequest,
    db: Session = Depends(get_db)
):
    """为指定 Mock 规则生成测试数据"""
    try:
        # 获取 Mock 规则。
        rule = db.query(MockRule).filter(MockRule.id == rule_id).first()
        if not rule:
            raise HTTPException(status_code=404, detail="Mock 规则不存在")
        
        ai_service = AITestDataService()
        
        # 构建现有字段信息
        existing_fields = {}
        if rule.mock_response_params:
            existing_fields.update(rule.mock_response_params)
        if rule.mock_request_params:
            existing_fields.update(rule.mock_request_params)
        
        test_scenarios = await ai_service.generate_test_scenarios(
            description=request.description or rule.description or f"{rule.method} {rule.url_pattern}",
            data_type=request.data_type,
            method=rule.method,
            url_pattern=rule.url_pattern,
            existing_fields=existing_fields if existing_fields else None,
            provider_id=request.provider_id
        )
        
        return TestDataGenerateResponse(
            success=True,
            data=test_scenarios
        )
        
    except HTTPException:
        raise
    except Exception as e:
        return TestDataGenerateResponse(
            success=False,
            error=str(e)
        )
