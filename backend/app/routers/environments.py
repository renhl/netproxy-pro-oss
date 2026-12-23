"""
环境配置管理 API
提供环境配置的 CRUD 操作和快速切换功能
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import and_
from typing import List, Optional
from pydantic import BaseModel, Field
from app.models.database import get_db
from app.models.environment import Environment

router = APIRouter(prefix="/api/environments", tags=["environments"])


# Pydantic 模型
class EnvironmentBase(BaseModel):
    name: str = Field(min_length=1, max_length=100, description="环境名称，1-100个字符")
    description: Optional[str] = Field(default=None, max_length=500)
    host_mappings: Optional[str] = Field(default=None)  # hosts 文件内容不限制大小
    is_enabled: bool = True


class EnvironmentCreate(EnvironmentBase):
    pass


class EnvironmentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    host_mappings: Optional[str] = Field(default=None)  # hosts 文件内容不限制大小
    is_enabled: Optional[bool] = None


class EnvironmentResponse(EnvironmentBase):
    id: int
    is_active: bool
    created_at: str
    updated_at: str
    
    class Config:
        from_attributes = True


# API 端点

@router.get("/", response_model=List[EnvironmentResponse])
def get_environments(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """获取所有环境配置"""
    environments = db.query(Environment).offset(skip).limit(limit).all()
    return [
        EnvironmentResponse(
            id=env.id,
            name=env.name,
            description=env.description,
            host_mappings=env.host_mappings,
            is_enabled=env.is_enabled,
            is_active=env.is_active,
            created_at=env.created_at.isoformat() if env.created_at else "",
            updated_at=env.updated_at.isoformat() if env.updated_at else ""
        )
        for env in environments
    ]


@router.get("/{environment_id}", response_model=EnvironmentResponse)
def get_environment(environment_id: int, db: Session = Depends(get_db)):
    """获取指定环境配置"""
    environment = db.query(Environment).filter(Environment.id == environment_id).first()
    if not environment:
        raise HTTPException(status_code=404, detail="环境配置不存在")
    
    return EnvironmentResponse(
        id=environment.id,
        name=environment.name,
        description=environment.description,
        host_mappings=environment.host_mappings,
        is_enabled=environment.is_enabled,
        is_active=environment.is_active,
        created_at=environment.created_at.isoformat() if environment.created_at else "",
        updated_at=environment.updated_at.isoformat() if environment.updated_at else ""
    )


@router.post("/", response_model=EnvironmentResponse)
def create_environment(
    environment: EnvironmentCreate,
    db: Session = Depends(get_db)
):
    """创建新环境配置"""
    # 检查名称是否已存在
    existing = db.query(Environment).filter(Environment.name == environment.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="环境名称已存在")
    
    new_environment = Environment(
        name=environment.name,
        description=environment.description,
        host_mappings=environment.host_mappings or "# 请添加 Host 映射\n# 格式: IP domain1 domain2 ...\n",
        is_enabled=environment.is_enabled,
        is_active=False  # 新创建的环境默认不激活
    )
    
    db.add(new_environment)
    db.commit()
    db.refresh(new_environment)
    
    return EnvironmentResponse(
        id=new_environment.id,
        name=new_environment.name,
        description=new_environment.description,
        host_mappings=new_environment.host_mappings,
        is_enabled=new_environment.is_enabled,
        is_active=new_environment.is_active,
        created_at=new_environment.created_at.isoformat() if new_environment.created_at else "",
        updated_at=new_environment.updated_at.isoformat() if new_environment.updated_at else ""
    )


@router.put("/{environment_id}", response_model=EnvironmentResponse)
def update_environment(
    environment_id: int,
    environment_update: EnvironmentUpdate,
    db: Session = Depends(get_db)
):
    """更新环境配置"""
    environment = db.query(Environment).filter(Environment.id == environment_id).first()
    if not environment:
        raise HTTPException(status_code=404, detail="环境配置不存在")
    
    # 如果要修改名称，检查新名称是否已存在
    if environment_update.name and environment_update.name != environment.name:
        existing = db.query(Environment).filter(
            and_(
                Environment.name == environment_update.name,
                Environment.id != environment_id
            )
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="环境名称已存在")
    
    # 更新字段
    if environment_update.name is not None:
        environment.name = environment_update.name
    if environment_update.description is not None:
        environment.description = environment_update.description
    if environment_update.host_mappings is not None:
        environment.host_mappings = environment_update.host_mappings
    if environment_update.is_enabled is not None:
        environment.is_enabled = environment_update.is_enabled
    
    db.commit()
    db.refresh(environment)
    
    return EnvironmentResponse(
        id=environment.id,
        name=environment.name,
        description=environment.description,
        host_mappings=environment.host_mappings,
        is_enabled=environment.is_enabled,
        is_active=environment.is_active,
        created_at=environment.created_at.isoformat() if environment.created_at else "",
        updated_at=environment.updated_at.isoformat() if environment.updated_at else ""
    )


@router.delete("/{environment_id}")
def delete_environment(environment_id: int, db: Session = Depends(get_db)):
    """删除环境配置"""
    environment = db.query(Environment).filter(Environment.id == environment_id).first()
    if not environment:
        raise HTTPException(status_code=404, detail="环境配置不存在")
    
    # 不允许删除激活的环境
    if environment.is_active:
        raise HTTPException(status_code=400, detail="不能删除当前激活的环境，请先切换到其他环境")
    
    db.delete(environment)
    db.commit()
    
    return {"message": "环境配置已删除"}


@router.post("/{environment_id}/activate")
def activate_environment(environment_id: int, db: Session = Depends(get_db)):
    """激活指定环境（快速切换）"""
    environment = db.query(Environment).filter(Environment.id == environment_id).first()
    if not environment:
        raise HTTPException(status_code=404, detail="环境配置不存在")
    
    if not environment.is_enabled:
        raise HTTPException(status_code=400, detail="该环境已禁用，无法激活")
    
    # 取消所有环境的激活状态
    db.query(Environment).update({"is_active": False})
    
    # 激活指定环境
    environment.is_active = True
    
    db.commit()
    db.refresh(environment)
    
    # 清除 proxy_service 的 host 映射缓存
    from app.services.proxy_service import proxy_service
    proxy_service.clear_host_mapping_cache()
    
    return {
        "message": f"已切换到环境: {environment.name}",
        "environment": EnvironmentResponse(
            id=environment.id,
            name=environment.name,
            description=environment.description,
            host_mappings=environment.host_mappings,
            is_enabled=environment.is_enabled,
            is_active=environment.is_active,
            created_at=environment.created_at.isoformat() if environment.created_at else "",
            updated_at=environment.updated_at.isoformat() if environment.updated_at else ""
        )
    }


@router.get("/active/current")
def get_active_environment(db: Session = Depends(get_db)):
    """获取当前激活的环境"""
    active_env = db.query(Environment).filter(Environment.is_active == True).first()
    if not active_env:
        return {"message": "当前没有激活的环境", "environment": None}
    
    return {
        "message": "获取成功",
        "environment": EnvironmentResponse(
            id=active_env.id,
            name=active_env.name,
            description=active_env.description,
            host_mappings=active_env.host_mappings,
            is_enabled=active_env.is_enabled,
            is_active=active_env.is_active,
            created_at=active_env.created_at.isoformat() if active_env.created_at else "",
            updated_at=active_env.updated_at.isoformat() if active_env.updated_at else ""
        )
    }


# ==================== 自动捕获配置 API ====================

from app.models.pending_host_mapping import PendingHostMapping, AutoCaptureConfig


class AutoCaptureConfigResponse(BaseModel):
    id: int
    enabled: bool
    access_threshold: int
    ignored_domains: Optional[List[str]] = None
    created_at: str
    updated_at: str
    
    class Config:
        from_attributes = True


class AutoCaptureConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    access_threshold: Optional[int] = Field(default=None, ge=1, le=10000)
    ignored_domains: Optional[List[str]] = None


class PendingHostMappingResponse(BaseModel):
    id: int
    domain: str
    resolved_ips: Optional[List[str]] = None
    access_count: int
    first_seen: str
    last_seen: str
    is_ignored: bool
    is_added: bool
    
    class Config:
        from_attributes = True


@router.get("/auto-capture/config", response_model=AutoCaptureConfigResponse)
def get_auto_capture_config(db: Session = Depends(get_db)):
    """获取自动捕获配置"""
    config = db.query(AutoCaptureConfig).first()
    if not config:
        # 创建默认配置
        config = AutoCaptureConfig(
            enabled=True,
            access_threshold=10,
            ignored_domains=[
                "localhost",
                "127.0.0.1",
                "*.google.com",
                "*.googleapis.com",
                "*.gstatic.com",
                "*.apple.com",
                "*.icloud.com",
                "*.cdn.com",
                "*.cloudflare.com"
            ]
        )
        db.add(config)
        db.commit()
        db.refresh(config)
    
    return AutoCaptureConfigResponse(
        id=config.id,
        enabled=config.enabled,
        access_threshold=config.access_threshold,
        ignored_domains=config.ignored_domains,
        created_at=config.created_at.isoformat() if config.created_at else "",
        updated_at=config.updated_at.isoformat() if config.updated_at else ""
    )


@router.put("/auto-capture/config", response_model=AutoCaptureConfigResponse)
def update_auto_capture_config(
    config_update: AutoCaptureConfigUpdate,
    db: Session = Depends(get_db)
):
    """更新自动捕获配置"""
    config = db.query(AutoCaptureConfig).first()
    if not config:
        raise HTTPException(status_code=404, detail="配置不存在")
    
    if config_update.enabled is not None:
        config.enabled = config_update.enabled
    if config_update.access_threshold is not None:
        config.access_threshold = config_update.access_threshold
    if config_update.ignored_domains is not None:
        config.ignored_domains = config_update.ignored_domains
    
    db.commit()
    db.refresh(config)
    
    return AutoCaptureConfigResponse(
        id=config.id,
        enabled=config.enabled,
        access_threshold=config.access_threshold,
        ignored_domains=config.ignored_domains,
        created_at=config.created_at.isoformat() if config.created_at else "",
        updated_at=config.updated_at.isoformat() if config.updated_at else ""
    )


@router.get("/pending-mappings/", response_model=List[PendingHostMappingResponse])
def get_pending_mappings(
    skip: int = 0,
    limit: int = 100,
    show_ignored: bool = False,
    show_added: bool = False,
    db: Session = Depends(get_db)
):
    """获取待处理的 Host 映射（只显示达到阈值的）"""
    # 获取访问阈值
    config = db.query(AutoCaptureConfig).first()
    threshold = config.access_threshold if config else 10
    
    query = db.query(PendingHostMapping)
    
    # 只显示访问次数达到阈值的记录
    query = query.filter(PendingHostMapping.access_count >= threshold)
    
    if not show_ignored:
        query = query.filter(PendingHostMapping.is_ignored == False)
    if not show_added:
        query = query.filter(PendingHostMapping.is_added == False)
    
    pendings = query.order_by(PendingHostMapping.access_count.desc()).offset(skip).limit(limit).all()
    
    return [
        PendingHostMappingResponse(
            id=p.id,
            domain=p.domain,
            resolved_ips=p.resolved_ips,
            access_count=p.access_count,
            first_seen=p.first_seen.isoformat() if p.first_seen else "",
            last_seen=p.last_seen.isoformat() if p.last_seen else "",
            is_ignored=p.is_ignored,
            is_added=p.is_added
        )
        for p in pendings
    ]


@router.post("/pending-mappings/{pending_id}/ignore")
def ignore_pending_mapping(pending_id: int, db: Session = Depends(get_db)):
    """忽略待处理的映射，并自动添加到忽略域名列表"""
    pending = db.query(PendingHostMapping).filter(PendingHostMapping.id == pending_id).first()
    if not pending:
        raise HTTPException(status_code=404, detail="待处理映射不存在")
    
    # 获取自动捕获配置
    auto_capture_config = db.query(AutoCaptureConfig).first()
    if auto_capture_config:
        # 获取当前忽略的域名列表
        ignored_domains = auto_capture_config.ignored_domains or []
        
        # 如果域名不在忽略列表中，则添加
        if pending.domain not in ignored_domains:
            ignored_domains.append(pending.domain)
            auto_capture_config.ignored_domains = ignored_domains
            db.add(auto_capture_config)
    
    # 标记为已忽略
    pending.is_ignored = True
    db.commit()
    
    return {
        "message": "已忽略",
        "domain": pending.domain,
        "added_to_ignore_list": True
    }


@router.post("/pending-mappings/{pending_id}/add-to-environment")
def add_pending_to_environment(
    pending_id: int,
    environment_id: int,
    db: Session = Depends(get_db)
):
    """将待处理的映射添加到指定环境"""
    pending = db.query(PendingHostMapping).filter(PendingHostMapping.id == pending_id).first()
    if not pending:
        raise HTTPException(status_code=404, detail="待处理映射不存在")
    
    environment = db.query(Environment).filter(Environment.id == environment_id).first()
    if not environment:
        raise HTTPException(status_code=404, detail="环境不存在")
    
    # 选择最常用的 IP（第一个）
    ip = pending.resolved_ips[0] if pending.resolved_ips else ""
    if not ip:
        raise HTTPException(status_code=400, detail="没有可用的 IP 地址")
    
    # 添加到环境的 host_mappings
    current_mappings = environment.host_mappings or ""
    new_mapping = f"\n{ip} {pending.domain}\n"
    environment.host_mappings = current_mappings + new_mapping
    
    # 标记为已添加
    pending.is_added = True
    
    db.commit()
    
    # 清除 Host 映射缓存
    from app.services.proxy_service import proxy_service
    proxy_service.clear_host_mapping_cache()
    
    return {"message": "已添加到环境配置"}


@router.delete("/pending-mappings/{pending_id}")
def delete_pending_mapping(pending_id: int, db: Session = Depends(get_db)):
    """删除待处理的映射"""
    pending = db.query(PendingHostMapping).filter(PendingHostMapping.id == pending_id).first()
    if not pending:
        raise HTTPException(status_code=404, detail="待处理映射不存在")
    
    db.delete(pending)
    db.commit()
    
    return {"message": "已删除"}


@router.post("/pending-mappings/clear-all")
def clear_all_pending_mappings(db: Session = Depends(get_db)):
    """清空所有待处理的映射"""
    db.query(PendingHostMapping).delete()
    db.commit()
    
    return {"message": "已清空所有待处理映射"}
