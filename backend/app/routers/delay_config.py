from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
import logging
import json
from app.models.database import get_db
from app.models.delay_config import DelayConfig
from pydantic import BaseModel

router = APIRouter(prefix="/api/delay", tags=["delay"])
logger = logging.getLogger(__name__)

class DelayConfigCreate(BaseModel):
    name: str
    description: Optional[str] = None
    global_delay_enabled: bool = False
    global_delay_ms: int = 0
    domain_delay_enabled: bool = False
    domain_delay_config: str = "{}"
    random_delay_enabled: bool = False
    random_delay_min: int = 0
    random_delay_max: int = 1000
    is_enabled: bool = True

class DelayConfigUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    global_delay_enabled: Optional[bool] = None
    global_delay_ms: Optional[int] = None
    domain_delay_enabled: Optional[bool] = None
    domain_delay_config: Optional[str] = None
    random_delay_enabled: Optional[bool] = None
    random_delay_min: Optional[int] = None
    random_delay_max: Optional[int] = None
    is_enabled: Optional[bool] = None

class DomainDelayConfig(BaseModel):
    domain: str
    delay_ms: int
    enabled: bool = True


def _parse_domain_delay_config(raw_config: Optional[str]) -> dict:
    if not raw_config:
        return {}
    try:
        parsed = json.loads(raw_config)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _delay_status_payload(config: Optional[DelayConfig]) -> dict:
    if not config:
        return {
            "enabled": False,
            "global_delay_enabled": False,
            "global_delay_ms": 0,
            "domain_delay_enabled": False,
            "domain_delays": {},
            "random_delay_enabled": False,
            "random_delay_min": 0,
            "random_delay_max": 1000
        }

    return {
        "enabled": config.is_enabled,
        "global_delay_enabled": config.global_delay_enabled,
        "global_delay_ms": config.global_delay_ms,
        "domain_delay_enabled": config.domain_delay_enabled,
        "domain_delays": _parse_domain_delay_config(config.domain_delay_config),
        "random_delay_enabled": config.random_delay_enabled,
        "random_delay_min": config.random_delay_min,
        "random_delay_max": config.random_delay_max
    }


def _refresh_proxy_delay_cache(raise_on_error: bool = False) -> None:
    try:
        from app.services.proxy_service import proxy_service
        proxy_service.refresh_delay_cache()
    except Exception as e:
        if raise_on_error:
            raise
        logger.warning("刷新延迟配置缓存失败: %s", e)

@router.get("/configs")
def get_delay_configs(db: Session = Depends(get_db)):
    """获取所有延迟配置"""
    configs = db.query(DelayConfig).order_by(DelayConfig.created_at.desc()).all()
    return [config.to_dict() for config in configs]

@router.get("/configs/default")
def get_default_delay_config(db: Session = Depends(get_db)):
    """获取默认延迟配置"""
    config = db.query(DelayConfig).filter(DelayConfig.is_default == True).first()
    if not config:
        # 如果没有默认配置，创建一个
        config = DelayConfig(
            name="默认延迟配置",
            description="系统默认的网络延迟配置",
            is_default=True,
            is_enabled=True
        )
        db.add(config)
        db.commit()
        db.refresh(config)
    return config.to_dict()

@router.get("/configs/{config_id}")
def get_delay_config(config_id: int, db: Session = Depends(get_db)):
    """获取指定延迟配置"""
    config = db.query(DelayConfig).filter(DelayConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="延迟配置不存在")
    return config.to_dict()

@router.post("/configs")
def create_delay_config(config_data: DelayConfigCreate, db: Session = Depends(get_db)):
    """创建延迟配置"""
    try:
        # 验证域名延迟配置 JSON 格式。
        if config_data.domain_delay_config:
            json.loads(config_data.domain_delay_config)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="域名延迟配置格式错误")
    
    config = DelayConfig(**config_data.dict())
    db.add(config)
    db.commit()
    db.refresh(config)
    _refresh_proxy_delay_cache()
    return config.to_dict()

@router.put("/configs/{config_id}")
def update_delay_config(config_id: int, config_data: DelayConfigUpdate, db: Session = Depends(get_db)):
    """更新延迟配置"""
    config = db.query(DelayConfig).filter(DelayConfig.id == config_id).first()
    
    # 如果配置不存在，自动创建一个
    if not config:
        # 为特定ID创建配置（通常是ID=1的默认配置）
        config = DelayConfig(
            id=config_id,
            name=config_data.name or "默认延迟配置",
            description=config_data.description or "系统默认的网络延迟配置",
            global_delay_enabled=config_data.global_delay_enabled or False,
            global_delay_ms=config_data.global_delay_ms or 0,
            domain_delay_enabled=config_data.domain_delay_enabled or False,
            domain_delay_config=config_data.domain_delay_config or "{}",
            random_delay_enabled=config_data.random_delay_enabled or False,
            random_delay_min=config_data.random_delay_min or 0,
            random_delay_max=config_data.random_delay_max or 1000,
            is_enabled=config_data.is_enabled if config_data.is_enabled is not None else True,
            is_default=(config_id == 1)  # ID为1的配置设为默认
        )
        db.add(config)
        db.commit()
        db.refresh(config)
        _refresh_proxy_delay_cache()
        return config.to_dict()
    
    # 验证域名延迟配置 JSON 格式。
    if config_data.domain_delay_config is not None:
        try:
            json.loads(config_data.domain_delay_config)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="域名延迟配置格式错误")
    
    # 更新字段
    for field, value in config_data.dict(exclude_unset=True).items():
        setattr(config, field, value)
    
    db.commit()
    db.refresh(config)
    _refresh_proxy_delay_cache()
    return config.to_dict()

@router.delete("/configs/{config_id}")
def delete_delay_config(config_id: int, db: Session = Depends(get_db)):
    """删除延迟配置"""
    config = db.query(DelayConfig).filter(DelayConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="延迟配置不存在")
    
    if config.is_default:
        raise HTTPException(status_code=400, detail="不能删除默认配置")
    
    db.delete(config)
    db.commit()
    _refresh_proxy_delay_cache()
    return {"message": "延迟配置已删除"}

@router.post("/configs/{config_id}/set-default")
def set_default_delay_config(config_id: int, db: Session = Depends(get_db)):
    """设置默认延迟配置"""
    config = db.query(DelayConfig).filter(DelayConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="延迟配置不存在")
    
    # 取消其他配置的默认状态
    db.query(DelayConfig).update({"is_default": False})
    
    # 设置当前配置为默认
    config.is_default = True
    db.commit()
    db.refresh(config)
    _refresh_proxy_delay_cache()
    
    return config.to_dict()

@router.post("/configs/{config_id}/domain")
def add_domain_delay(config_id: int, domain_config: DomainDelayConfig, db: Session = Depends(get_db)):
    """添加域名延迟配置"""
    config = db.query(DelayConfig).filter(DelayConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="延迟配置不存在")
    
    # 解析现有的域名配置
    try:
        domain_configs = json.loads(config.domain_delay_config or "{}")
    except json.JSONDecodeError:
        domain_configs = {}
    
    # 添加新的域名配置
    domain_configs[domain_config.domain] = {
        "delay_ms": domain_config.delay_ms,
        "enabled": domain_config.enabled
    }
    
    # 更新配置
    config.domain_delay_config = json.dumps(domain_configs)
    db.commit()
    db.refresh(config)
    _refresh_proxy_delay_cache()
    
    return config.to_dict()

@router.delete("/configs/{config_id}/domain/{domain}")
def remove_domain_delay(config_id: int, domain: str, db: Session = Depends(get_db)):
    """移除域名延迟配置"""
    config = db.query(DelayConfig).filter(DelayConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="延迟配置不存在")
    
    # 解析现有的域名配置
    try:
        domain_configs = json.loads(config.domain_delay_config or "{}")
    except json.JSONDecodeError:
        domain_configs = {}
    
    # 移除域名配置
    if domain in domain_configs:
        del domain_configs[domain]
        config.domain_delay_config = json.dumps(domain_configs)
        db.commit()
        db.refresh(config)
        _refresh_proxy_delay_cache()
    
    return config.to_dict()

@router.get("/status")
def get_delay_status(db: Session = Depends(get_db)):
    """获取当前延迟状态"""
    config = db.query(DelayConfig).filter(
        DelayConfig.is_default == True
    ).first()

    return _delay_status_payload(config)

@router.post("/refresh-cache")
def refresh_delay_cache():
    """刷新代理服务的延迟配置缓存"""
    try:
        _refresh_proxy_delay_cache(raise_on_error=True)
        return {"message": "延迟配置缓存已刷新"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"刷新缓存失败: {str(e)}")
