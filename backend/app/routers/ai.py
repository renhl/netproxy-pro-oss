from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from urllib.parse import urlparse

from app.models.database import get_db
from app.models.scenario import Scenario, ScenarioExecution, ScenarioRecording, ScenarioRequest
from app.services.ai_provider_service import ai_provider_service
from app.services.ai_selection import AISelection, selection_dependency
from app.services.ai_test_case_service import ai_test_case_service
from app.services.proxy_service import proxy_service

AI_PROVIDER_PATTERN = "^(codex|openai|openrouter|deepseek|siliconflow|groq|bailian|aliyun|moonshot|minimax|zhipu|ollama|custom)$"


def verify_local_origin(request: Request) -> None:
    """防止外部网页跨站调用本机 AI Key。"""
    client_host = (request.client.host if request.client else "").lower()
    if client_host not in {"localhost", "127.0.0.1", "::1", "testclient"}:
        raise HTTPException(status_code=403, detail="AI 接口只允许当前电脑调用")

    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return
    origin_host = (urlparse(origin).hostname or "").lower()
    request_host = (request.url.hostname or "").lower()
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if origin_host in local_hosts or origin_host == request_host:
        return
    raise HTTPException(status_code=403, detail="AI 接口只允许本机应用页面调用")

router = APIRouter(
    prefix="/api/ai",
    tags=["AI 分析"],
    dependencies=[Depends(verify_local_origin), Depends(selection_dependency)],
)


class AIProviderCreate(AISelection):
    name: Optional[str] = None
    provider_type: str = Field(default="openai", pattern=AI_PROVIDER_PATTERN)
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None
    enabled: bool = True
    is_default: bool = False
    temperature: float = Field(default=0.2, ge=0, le=2)
    timeout_seconds: int = Field(default=45, ge=5, le=180)


class AIProviderUpdate(AISelection):
    name: Optional[str] = None
    provider_type: Optional[str] = Field(default=None, pattern=AI_PROVIDER_PATTERN)
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None
    enabled: Optional[bool] = None
    is_default: Optional[bool] = None
    temperature: Optional[float] = Field(default=None, ge=0, le=2)
    timeout_seconds: Optional[int] = Field(default=None, ge=5, le=180)


class CapturedRequestPayload(AISelection):
    request: Dict[str, Any]
    provider_id: Optional[int] = None
    objective: Optional[str] = ""


class TrafficAnalysisPayload(AISelection):
    requests: List[Dict[str, Any]] = Field(default_factory=list)
    provider_id: Optional[int] = None
    scope: str = "monitor_filtered"


class TrafficSearchPayload(AISelection):
    query: str = Field(min_length=1, max_length=500)
    requests: List[Dict[str, Any]] = Field(default_factory=list)
    provider_id: Optional[int] = None


class AICommandPayload(AISelection):
    command: str = Field(min_length=1, max_length=500)
    app_context: Dict[str, Any] = Field(default_factory=dict)
    provider_id: Optional[int] = None


class MockRuleGeneratePayload(AISelection):
    requirement: str = Field(min_length=1, max_length=1200)
    request: Optional[Dict[str, Any]] = None
    provider_id: Optional[int] = None


class ScenarioAnalysisPayload(AISelection):
    scenario_id: int = Field(ge=1)
    recording_id: Optional[int] = Field(default=None, ge=1)
    provider_id: Optional[int] = None
    context: Optional[Dict[str, Any]] = None  # Exact, user-reviewed snapshot from the new workbench.


class SaveAITestCasesPayload(BaseModel):
    cases: List[Dict[str, Any]] = Field(default_factory=list)
    source_type: str = Field(default="traffic", max_length=40)
    source_id: Optional[str] = Field(default=None, max_length=120)
    provider: Optional[Dict[str, Any]] = None


class SaveAndRunAITestCasesPayload(SaveAITestCasesPayload):
    timeout_seconds: int = Field(default=30, ge=3, le=120)


class RunAITestCasePayload(BaseModel):
    timeout_seconds: int = Field(default=30, ge=3, le=120)


class RunAITestCasesBatchPayload(BaseModel):
    ids: List[int] = Field(default_factory=list)
    timeout_seconds: int = Field(default=30, ge=3, le=120)


@router.get("/capabilities")
async def get_ai_capabilities():
    return {"success": True, "data": {"workbench_version": 2, "local_only_provider_id": 0, "reviewed_scenario_context": True, "model_selection": True, "skill_evidence_analysis": True}}


@router.get("/provider-presets")
async def get_provider_presets(_: None = Depends(verify_local_origin)):
    """获取内置 Provider 预设。"""
    return {"success": True, "data": ai_provider_service.provider_presets()}


@router.get("/codex-defaults")
async def get_codex_defaults(_: None = Depends(verify_local_origin)):
    """获取本机 Codex 的非敏感 Provider 默认值。"""
    return {"success": True, "data": ai_provider_service.local_codex_defaults()}


@router.get("/providers")
async def list_providers(db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """获取 AI Provider 列表，API Key 始终脱敏。"""
    providers = ai_provider_service.list_providers(db)
    return {"success": True, "data": [ai_provider_service.serialize_provider(item) for item in providers]}


@router.post("/providers")
async def create_provider(payload: AIProviderCreate, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """创建 AI Provider。"""
    try:
        provider = ai_provider_service.create_provider(db, payload.model_dump(exclude_none=True))
        return {"success": True, "data": ai_provider_service.serialize_provider(provider)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/providers/{provider_id}")
async def update_provider(provider_id: int, payload: AIProviderUpdate, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """更新 AI Provider。未传 api_key 时保留原 Key；传空字符串则清空。"""
    provider = ai_provider_service.get_provider(db, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="AI Provider 不存在")
    try:
        provider = ai_provider_service.update_provider(db, provider, payload.model_dump(exclude_unset=True))
        return {"success": True, "data": ai_provider_service.serialize_provider(provider)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/providers/{provider_id}")
async def delete_provider(provider_id: int, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """删除 AI Provider。"""
    provider = ai_provider_service.get_provider(db, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="AI Provider 不存在")
    ai_provider_service.delete_provider(db, provider)
    return {"success": True, "message": "AI Provider 已删除"}


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: int, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """测试 AI Provider 连接。"""
    return await ai_provider_service.test_provider(db, provider_id)


@router.post("/generate-test-cases")
async def generate_test_cases(payload: CapturedRequestPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """基于抓包请求/响应生成接口测试用例。"""
    return await ai_provider_service.generate_test_cases(
        db=db,
        request_data=payload.request,
        provider_id=payload.provider_id,
        objective=payload.objective or "",
    )


@router.post("/test-cases")
async def save_ai_test_cases(payload: SaveAITestCasesPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """保存 AI 生成的接口测试用例，供后续执行和复用。"""
    if not payload.cases:
        raise HTTPException(status_code=400, detail="没有可保存的测试用例")
    saved = ai_test_case_service.create_cases(
        db,
        payload.cases,
        source_type=payload.source_type,
        source_id=payload.source_id,
        provider=payload.provider,
    )
    if not saved:
        raise HTTPException(status_code=400, detail="没有可保存的有效测试用例")
    return {"success": True, "data": [ai_test_case_service.serialize(item) for item in saved]}


@router.post("/test-cases/save-and-run")
async def save_and_run_ai_test_cases(payload: SaveAndRunAITestCasesPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """保存 AI 生成的接口测试用例并立即执行，形成从抓包到回归验证的一步式工作流。"""
    if not payload.cases:
        raise HTTPException(status_code=400, detail="没有可保存的测试用例")
    saved = ai_test_case_service.create_cases(
        db,
        payload.cases,
        source_type=payload.source_type,
        source_id=payload.source_id,
        provider=payload.provider,
    )
    if not saved:
        raise HTTPException(status_code=400, detail="没有可保存的有效测试用例")
    run_payload = await ai_test_case_service.run_cases(db, saved, payload.timeout_seconds)
    return {
        "success": True,
        "data": {
            "cases": [item["case"] for item in run_payload["results"]],
            "results": run_payload["results"],
            "summary": run_payload["summary"],
        },
    }


@router.get("/test-cases")
async def list_ai_test_cases(
    status: Optional[str] = Query(default=None, max_length=40),
    source_type: Optional[str] = Query(default=None, max_length=40),
    keyword: Optional[str] = Query(default=None, max_length=120),
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """列出已保存的 AI 测试用例。"""
    cases = ai_test_case_service.list_cases(db, status=status, source_type=source_type, keyword=keyword, limit=limit)
    return {"success": True, "data": [ai_test_case_service.serialize(item) for item in cases]}


@router.get("/test-cases/{case_id}")
async def get_ai_test_case(case_id: int, db: Session = Depends(get_db)):
    """获取单个 AI 测试用例详情。"""
    case_item = ai_test_case_service.get_case(db, case_id)
    if not case_item:
        raise HTTPException(status_code=404, detail="测试用例不存在")
    return {"success": True, "data": ai_test_case_service.serialize(case_item)}


@router.delete("/test-cases/{case_id}")
async def delete_ai_test_case(case_id: int, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """删除 AI 测试用例。"""
    case_item = ai_test_case_service.get_case(db, case_id)
    if not case_item:
        raise HTTPException(status_code=404, detail="测试用例不存在")
    ai_test_case_service.delete_case(db, case_item)
    return {"success": True, "message": "测试用例已删除"}


@router.post("/test-cases/{case_id}/run")
async def run_ai_test_case(
    case_id: int,
    payload: RunAITestCasePayload = RunAITestCasePayload(),
    db: Session = Depends(get_db),
    _: None = Depends(verify_local_origin),
):
    """执行单个 AI 测试用例并记录结果。"""
    case_item = ai_test_case_service.get_case(db, case_id)
    if not case_item:
        raise HTTPException(status_code=404, detail="测试用例不存在")
    return {"success": True, "data": await ai_test_case_service.run_case(db, case_item, payload.timeout_seconds)}


@router.post("/test-cases/run-batch")
async def run_ai_test_cases_batch(
    payload: RunAITestCasesBatchPayload,
    db: Session = Depends(get_db),
    _: None = Depends(verify_local_origin),
):
    """批量执行 AI 测试用例。"""
    if not payload.ids:
        raise HTTPException(status_code=400, detail="请选择要执行的测试用例")
    cases = []
    missing_results = []
    for case_id in payload.ids[:50]:
        case_item = ai_test_case_service.get_case(db, case_id)
        if not case_item:
            missing_results.append({"id": case_id, "success": False, "error": "测试用例不存在"})
            continue
        cases.append(case_item)
    run_payload = await ai_test_case_service.run_cases(db, cases, payload.timeout_seconds)
    results = missing_results + run_payload["results"]
    failed_missing = len(missing_results)
    return {
        "success": True,
        "data": {
            "results": results,
            "summary": {
                "total": len(results),
                "passed": run_payload["summary"]["passed"],
                "failed": run_payload["summary"]["failed"] + failed_missing,
            },
        },
    }


@router.post("/analyze-request-error")
async def analyze_request_error(payload: CapturedRequestPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """分析单个抓包请求的错误原因。"""
    return await ai_provider_service.analyze_request_error(
        db=db,
        request_data=payload.request,
        provider_id=payload.provider_id,
    )


@router.post("/analyze-traffic")
async def analyze_traffic(payload: TrafficAnalysisPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """分析当前筛选或全量抓包流量。"""
    requests = payload.requests or proxy_service.get_requests(80)
    return await ai_provider_service.analyze_traffic(
        db=db,
        requests=requests,
        provider_id=payload.provider_id,
        scope=payload.scope,
    )


@router.post("/search-traffic")
async def search_traffic(payload: TrafficSearchPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """用自然语言生成筛选计划并返回命中的抓包请求。"""
    requests = payload.requests or proxy_service.get_requests(300)
    return await ai_provider_service.search_traffic(
        db=db,
        query=payload.query,
        requests=requests,
        provider_id=payload.provider_id,
    )


@router.post("/command")
async def route_ai_command(payload: AICommandPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """全局 AI 命令中心：将自然语言解析为可执行动作。"""
    return await ai_provider_service.route_command(
        db=db,
        command=payload.command,
        app_context=payload.app_context,
        provider_id=payload.provider_id,
    )


@router.post("/generate-mock-rule")
async def generate_mock_rule(payload: MockRuleGeneratePayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """根据自然语言生成 Mock 规则草案。AI 可用时优先调用 Provider，失败时返回本地兜底草案。"""
    result = await ai_provider_service.generate_mock_rule(
        db=db,
        requirement=payload.requirement,
        request_data=payload.request,
        provider_id=payload.provider_id,
    )
    if result.get("success") and isinstance(result.get("data"), dict):
        data = result["data"]
        data["provider_source"] = data.get("source")
        data["source"] = "ai"
    return result


@router.get("/traffic-snapshot")
async def get_traffic_snapshot(limit: int = Query(default=80, ge=1, le=500)):
    """获取用于 AI 分析的实时流量快照。"""
    requests = [ai_provider_service.normalize_request(item) for item in proxy_service.get_requests(limit)]
    return {"success": True, "data": {"requests": requests, "total": len(requests), "proxy_running": proxy_service.is_running}}


@router.get("/scenario-context/{scenario_id}")
async def get_scenario_context(scenario_id: int, db: Session = Depends(get_db)):
    """只读取场景快照用于发送前预览，不调用模型。"""
    if scenario_id < 1:
        raise HTTPException(status_code=400, detail="场景 ID 必须为正数")
    return {"success": True, "data": _load_scenario_context(ScenarioAnalysisPayload(scenario_id=scenario_id), db)}


@router.post("/analyze-scenario")
async def analyze_scenario(payload: ScenarioAnalysisPayload, db: Session = Depends(get_db), _: None = Depends(verify_local_origin)):
    """分析已确认的场景快照；兼容旧客户端的服务端取数方式。"""
    context = payload.context if payload.context is not None else _load_scenario_context(payload, db)
    return await ai_provider_service.analyze_scenario(db, context, payload.provider_id)


def _load_scenario_context(payload: ScenarioAnalysisPayload, db: Session) -> Dict[str, Any]:
    scenario = db.query(Scenario).filter(Scenario.id == payload.scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail="场景不存在")

    recording = None
    if payload.recording_id:
        recording = (
            db.query(ScenarioRecording)
            .filter(ScenarioRecording.id == payload.recording_id, ScenarioRecording.scenario_id == scenario.id)
            .first()
        )
        if not recording:
            raise HTTPException(status_code=404, detail="录制不存在")
    else:
        recording = (
            db.query(ScenarioRecording)
            .filter(ScenarioRecording.scenario_id == scenario.id)
            .order_by(ScenarioRecording.created_at.desc())
            .first()
        )

    scenario_requests = []
    if recording:
        rows = (
            db.query(ScenarioRequest)
            .filter(ScenarioRequest.recording_id == recording.id)
            .order_by(ScenarioRequest.sequence.asc())
            .limit(120)
            .all()
        )
        scenario_requests = [_scenario_request_to_payload(item) for item in rows]

    executions = (
        db.query(ScenarioExecution)
        .filter(ScenarioExecution.scenario_id == scenario.id)
        .order_by(ScenarioExecution.created_at.desc())
        .limit(10)
        .all()
    )
    scenario_payload = {
        "scenario": {
            "id": scenario.id,
            "name": scenario.name,
            "description": scenario.description,
            "replay_config": scenario.replay_config or {},
        },
        "recording": _recording_to_payload(recording) if recording else None,
        "executions": [_execution_to_payload(item) for item in executions],
        "requests": scenario_requests,
    }
    return scenario_payload


def _scenario_request_to_payload(item: ScenarioRequest) -> Dict[str, Any]:
    return {
        "id": str(item.id),
        "sequence": item.sequence,
        "method": item.method,
        "url": item.url,
        "headers": item.headers or {},
        "request_body": item.body or "",
        "response_status": item.original_status_code or item.replay_status_code,
        "response_headers": item.original_headers or item.replay_headers or {},
        "response_body": item.original_body or item.replay_body or "",
        "response_time": item.original_response_time or item.replay_response_time,
        "status": "error" if (item.original_status_code and item.original_status_code >= 400) else "completed",
        "comparison": {
            "is_match": item.is_match,
            "diff_details": item.diff_details or [],
        },
    }


def _recording_to_payload(recording: ScenarioRecording) -> Dict[str, Any]:
    return {
        "id": recording.id,
        "name": recording.name,
        "status": recording.status,
        "total_requests": recording.total_requests,
        "filters": recording.filters or {},
        "started_at": recording.started_at.isoformat() + "Z" if recording.started_at else None,
        "completed_at": recording.completed_at.isoformat() + "Z" if recording.completed_at else None,
    }


def _execution_to_payload(execution: ScenarioExecution) -> Dict[str, Any]:
    return {
        "id": execution.id,
        "name": execution.name,
        "status": execution.status,
        "recording_id": execution.recording_id,
        "total_requests": execution.total_requests,
        "success_requests": execution.success_requests,
        "failed_requests": execution.failed_requests,
        "avg_response_time": execution.avg_response_time,
        "max_response_time": execution.max_response_time,
        "min_response_time": execution.min_response_time,
        "created_at": execution.created_at.isoformat() + "Z" if execution.created_at else None,
    }
