from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, model_validator
from datetime import datetime

from app.models.database import get_db
from app.models.scenario import Scenario, ScenarioRecording, ScenarioExecution
from app.services.scenario_service import scenario_service

router = APIRouter(prefix="/api/scenarios", tags=["场景测试"])

# ==================== 请求模型 ====================

class ScenarioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    recording_config: Optional[Dict] = None
    replay_config: Optional[Dict] = None

class ScenarioUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    recording_config: Optional[Dict] = None
    replay_config: Optional[Dict] = None

class RecordingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    filters: Optional[Dict] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_filters(cls, data: Any) -> Any:
        if not isinstance(data, dict) or not isinstance(data.get("filters"), dict):
            return data

        normalized = dict(data)
        filters = dict(normalized["filters"])
        for key in ("domains", "methods", "url_patterns"):
            value = filters.get(key)
            if isinstance(value, str):
                filters[key] = [item.strip() for item in value.split(",") if item.strip()]
            elif isinstance(value, list):
                filters[key] = [str(item).strip() for item in value if str(item).strip()]
        if filters.get("methods"):
            filters["methods"] = [str(method).upper() for method in filters["methods"]]
        normalized["filters"] = filters
        return normalized

class ExecutionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    recording_id: int = Field(ge=1)
    header_replacements: Optional[Dict] = None

    @model_validator(mode="before")
    @classmethod
    def accept_camel_case_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        normalized = dict(data)
        if "recording_id" not in normalized and "recordingId" in normalized:
            normalized["recording_id"] = normalized["recordingId"]
        if "header_replacements" not in normalized and "headerReplacements" in normalized:
            normalized["header_replacements"] = normalized["headerReplacements"]
        return normalized

# ==================== 响应模型 ====================

class ScenarioResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    created_by: Optional[int]
    created_at: str  # 改为字符串以便添加 'Z' 后缀
    updated_at: str  # 改为字符串以便添加 'Z' 后缀
    is_active: bool
    recording_config: Optional[Dict]
    replay_config: Optional[Dict]
    
    class Config:
        from_attributes = True
        
    @classmethod
    def from_orm(cls, obj):
        return cls(
            id=obj.id,
            name=obj.name,
            description=obj.description,
            created_by=obj.created_by,
            created_at=obj.created_at.isoformat() + 'Z' if obj.created_at else None,
            updated_at=obj.updated_at.isoformat() + 'Z' if obj.updated_at else None,
            is_active=obj.is_active,
            recording_config=obj.recording_config,
            replay_config=obj.replay_config
        )

class RecordingResponse(BaseModel):
    id: int
    scenario_id: int
    name: str
    description: Optional[str]
    status: str
    started_at: Optional[str]  # 改为字符串以便添加 'Z' 后缀
    completed_at: Optional[str]  # 改为字符串以便添加 'Z' 后缀
    total_requests: int
    filters: Optional[Dict]
    created_at: str  # 改为字符串以便添加 'Z' 后缀
    
    class Config:
        from_attributes = True
        
    @classmethod
    def from_orm(cls, obj):
        return cls(
            id=obj.id,
            scenario_id=obj.scenario_id,
            name=obj.name,
            description=obj.description,
            status=obj.status,
            started_at=obj.started_at.isoformat() + 'Z' if obj.started_at else None,
            completed_at=obj.completed_at.isoformat() + 'Z' if obj.completed_at else None,
            total_requests=obj.total_requests,
            filters=obj.filters,
            created_at=obj.created_at.isoformat() + 'Z' if obj.created_at else None
        )

class ExecutionResponse(BaseModel):
    id: int
    scenario_id: int
    recording_id: int
    name: str
    status: str
    started_at: Optional[str]  # 改为字符串以便添加 'Z' 后缀
    completed_at: Optional[str]  # 改为字符串以便添加 'Z' 后缀
    total_requests: int
    success_requests: int
    failed_requests: int
    avg_response_time: Optional[int]
    max_response_time: Optional[int]
    min_response_time: Optional[int]
    created_at: str  # 改为字符串以便添加 'Z' 后缀
    
    class Config:
        from_attributes = True
        
    @classmethod
    def from_orm(cls, obj):
        return cls(
            id=obj.id,
            scenario_id=obj.scenario_id,
            recording_id=obj.recording_id,
            name=obj.name,
            status=obj.status,
            started_at=obj.started_at.isoformat() + 'Z' if obj.started_at else None,
            completed_at=obj.completed_at.isoformat() + 'Z' if obj.completed_at else None,
            total_requests=obj.total_requests,
            success_requests=obj.success_requests,
            failed_requests=obj.failed_requests,
            avg_response_time=obj.avg_response_time,
            max_response_time=obj.max_response_time,
            min_response_time=obj.min_response_time,
            created_at=obj.created_at.isoformat() + 'Z' if obj.created_at else None
        )

class StatusResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Dict] = None

# ==================== 场景管理 ====================

@router.post("/", response_model=ScenarioResponse)
async def create_scenario(
    scenario_data: ScenarioCreate,
    db: Session = Depends(get_db)
):
    """创建测试场景"""
    try:
        scenario = scenario_service.create_scenario(
            db=db,
            name=scenario_data.name,
            description=scenario_data.description,
            created_by=None,
            recording_config=scenario_data.recording_config,
            replay_config=scenario_data.replay_config
        )
        return ScenarioResponse.from_orm(scenario)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/", response_model=List[ScenarioResponse])
async def get_scenarios(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """获取场景列表"""
    scenarios = scenario_service.get_scenarios(db, skip=skip, limit=limit)
    return [ScenarioResponse.from_orm(s) for s in scenarios]

@router.get("/{scenario_id}", response_model=ScenarioResponse)
async def get_scenario(
    scenario_id: int,
    db: Session = Depends(get_db)
):
    """获取单个场景"""
    scenario = scenario_service.get_scenario(db, scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="场景不存在")
    return ScenarioResponse.from_orm(scenario)

@router.put("/{scenario_id}", response_model=ScenarioResponse)
async def update_scenario(
    scenario_id: int,
    scenario_data: ScenarioUpdate,
    db: Session = Depends(get_db)
):
    """更新场景"""
    update_data = scenario_data.dict(exclude_unset=True)
    scenario = scenario_service.update_scenario(db, scenario_id, **update_data)
    if not scenario:
        raise HTTPException(status_code=404, detail="场景不存在")
    return ScenarioResponse.from_orm(scenario)

@router.delete("/{scenario_id}", response_model=StatusResponse)
async def delete_scenario(
    scenario_id: int,
    db: Session = Depends(get_db)
):
    """删除场景"""
    success = scenario_service.delete_scenario(db, scenario_id)
    if not success:
        raise HTTPException(status_code=404, detail="场景不存在")
    return StatusResponse(success=True, message="场景删除成功")

# ==================== 录制管理 ====================

@router.post("/{scenario_id}/recordings", response_model=RecordingResponse)
async def start_recording(
    scenario_id: int,
    recording_data: RecordingCreate,
    db: Session = Depends(get_db)
):
    """开始录制"""
    try:
        recording = scenario_service.start_recording(
            db=db,
            scenario_id=scenario_id,
            name=recording_data.name,
            description=recording_data.description,
            filters=recording_data.filters
        )
        if not recording:
            raise HTTPException(status_code=404, detail="场景不存在")
        return RecordingResponse.from_orm(recording)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/{scenario_id}/recordings/stop", response_model=RecordingResponse)
async def stop_recording(
    scenario_id: int,
    db: Session = Depends(get_db)
):
    """停止录制"""
    recording = scenario_service.stop_recording(db, scenario_id)
    if not recording:
        raise HTTPException(status_code=404, detail="没有活跃的录制会话")
    return RecordingResponse.from_orm(recording)

@router.get("/{scenario_id}/recordings", response_model=List[RecordingResponse])
async def get_recordings(
    scenario_id: int,
    db: Session = Depends(get_db)
):
    """获取录制列表"""
    recordings = scenario_service.get_recordings(db, scenario_id)
    return [RecordingResponse.from_orm(r) for r in recordings]

@router.get("/{scenario_id}/recording-status", response_model=StatusResponse)
async def get_recording_status(
    scenario_id: int
):
    """获取录制状态"""
    status = scenario_service.get_recording_status(scenario_id)
    return StatusResponse(success=True, message="获取录制状态成功", data=status)

@router.get("/recordings/{recording_id}/detail")
async def get_recording_detail(
    recording_id: int,
    db: Session = Depends(get_db)
):
    """获取录制详情"""
    detail = scenario_service.get_recording_detail(db, recording_id)
    if not detail:
        raise HTTPException(status_code=404, detail="录制不存在")
    return detail

@router.delete("/recordings/{recording_id}", response_model=StatusResponse)
async def delete_recording(
    recording_id: int,
    db: Session = Depends(get_db)
):
    """删除录制"""
    try:
        success = scenario_service.delete_recording(db, recording_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not success:
        raise HTTPException(status_code=404, detail="录制不存在")
    return StatusResponse(success=True, message="录制删除成功")

# ==================== 执行管理 ====================

@router.post("/{scenario_id}/executions", response_model=ExecutionResponse)
async def start_execution(
    scenario_id: int,
    execution_data: ExecutionCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """开始执行回放"""
    try:
        execution = await scenario_service.start_execution(
            db=db,
            scenario_id=scenario_id,
            recording_id=execution_data.recording_id,
            name=execution_data.name,
            header_replacements=execution_data.header_replacements
        )
        if not execution:
            raise HTTPException(status_code=404, detail="场景或录制不存在")
        return ExecutionResponse.from_orm(execution)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{scenario_id}/executions", response_model=List[ExecutionResponse])
async def get_executions(
    scenario_id: int,
    db: Session = Depends(get_db)
):
    """获取执行列表"""
    executions = scenario_service.get_executions(db, scenario_id)
    return [ExecutionResponse.from_orm(e) for e in executions]

@router.get("/{scenario_id}/execution-status", response_model=StatusResponse)
async def get_execution_status(
    scenario_id: int
):
    """获取执行状态"""
    status = scenario_service.get_execution_status(scenario_id)
    return StatusResponse(success=True, message="获取执行状态成功", data=status)

@router.get("/executions/{execution_id}/detail")
async def get_execution_detail(
    execution_id: int,
    db: Session = Depends(get_db)
):
    """获取执行详情"""
    detail = scenario_service.get_execution_detail(db, execution_id)
    if not detail:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    return detail

@router.delete("/executions/{execution_id}", response_model=StatusResponse)
async def delete_execution(
    execution_id: int,
    db: Session = Depends(get_db)
):
    """删除执行记录"""
    try:
        success = scenario_service.delete_execution(db, execution_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not success:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    return StatusResponse(success=True, message="执行记录删除成功")

@router.get("/executions/{execution_id}/results")
async def get_execution_results(
    execution_id: int,
    db: Session = Depends(get_db)
):
    """获取执行结果详情"""
    execution = db.query(ScenarioExecution).filter(
        ScenarioExecution.id == execution_id
    ).first()
    
    if not execution:
        raise HTTPException(status_code=404, detail="执行记录不存在")
    
    return {
        "execution_id": execution_id,
        "scenario_id": execution.scenario_id,
        "recording_id": execution.recording_id,
        "status": execution.status,
        "summary": {
            "total_requests": execution.total_requests,
            "success_requests": execution.success_requests,
            "failed_requests": execution.failed_requests,
            "avg_response_time": execution.avg_response_time,
            "max_response_time": execution.max_response_time,
            "min_response_time": execution.min_response_time
        },
        "results": execution.execution_results,
        "comparison_results": execution.comparison_results
    }

# ==================== 统计信息 ====================

@router.get("/{scenario_id}/stats")
async def get_scenario_stats(
    scenario_id: int,
    db: Session = Depends(get_db)
):
    """获取场景统计信息"""
    scenario = scenario_service.get_scenario(db, scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="场景不存在")
    
    recordings = scenario_service.get_recordings(db, scenario_id)
    executions = scenario_service.get_executions(db, scenario_id)
    
    # 计算统计信息
    total_recordings = len(recordings)
    total_executions = len(executions)
    completed_executions = len([e for e in executions if e.status == "completed"])
    
    # 最近执行的成功率
    recent_executions = executions[:10]  # 最近10次
    success_rate = 0
    if recent_executions:
        success_count = len([e for e in recent_executions if e.status == "completed" and e.failed_requests == 0])
        success_rate = (success_count / len(recent_executions)) * 100
    
    # 平均响应时间
    avg_response_times = [e.avg_response_time for e in executions if e.avg_response_time]
    overall_avg_response_time = sum(avg_response_times) / len(avg_response_times) if avg_response_times else 0
    
    return {
        "scenario_id": scenario_id,
        "scenario_name": scenario.name,
        "total_recordings": total_recordings,
        "total_executions": total_executions,
        "completed_executions": completed_executions,
        "success_rate": round(success_rate, 2),
        "avg_response_time": round(overall_avg_response_time, 2),
        "recording_status": scenario_service.get_recording_status(scenario_id),
        "execution_status": scenario_service.get_execution_status(scenario_id)
    }
