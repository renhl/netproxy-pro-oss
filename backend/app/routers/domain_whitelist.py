"""
域名白名单管理路由
"""
import fnmatch
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.models.database import get_db
from app.models.domain_whitelist import DomainWhitelist, ProxyFilterConfig

router = APIRouter(prefix="/api/domain-whitelist", tags=["domain-whitelist"])

class DomainWhitelistCreate(BaseModel):
    domain_pattern: str
    description: str = ""
    is_enabled: bool = True

class DomainWhitelistUpdate(BaseModel):
    domain_pattern: str = None
    description: str = None
    is_enabled: bool = None

class ProxyFilterConfigUpdate(BaseModel):
    enable_whitelist: bool = None
    auto_save_enabled: bool = None
    max_memory_requests: int = None

@router.get("/config")
async def get_filter_config(db: Session = Depends(get_db)):
    """获取代理过滤配置"""
    try:
        config = db.query(ProxyFilterConfig).filter(
            ProxyFilterConfig.user_id == 1
        ).first()
        
        if not config:
            # 创建默认配置
            config = ProxyFilterConfig(
                user_id=1,
                enable_whitelist=False,
                auto_save_enabled=False,
                max_memory_requests=10000
            )
            db.add(config)
            db.commit()
            db.refresh(config)
        
        return {
            "success": True,
            "data": config.to_dict()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取配置失败: {str(e)}")

@router.put("/config")
async def update_filter_config(
    config_update: ProxyFilterConfigUpdate,
    db: Session = Depends(get_db)
):
    """更新代理过滤配置"""
    try:
        config = db.query(ProxyFilterConfig).filter(
            ProxyFilterConfig.user_id == 1
        ).first()
        
        if not config:
            config = ProxyFilterConfig(user_id=1)
            db.add(config)
        
        # 更新配置
        if config_update.enable_whitelist is not None:
            config.enable_whitelist = config_update.enable_whitelist
        if config_update.auto_save_enabled is not None:
            config.auto_save_enabled = config_update.auto_save_enabled
        if config_update.max_memory_requests is not None:
            config.max_memory_requests = config_update.max_memory_requests
        
        db.commit()
        db.refresh(config)
        
        # 通知代理服务刷新配置
        from app.services.proxy_service import proxy_service
        proxy_service.refresh_filter_config()
        
        return {
            "success": True,
            "message": "配置更新成功",
            "data": config.to_dict()
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"更新配置失败: {str(e)}")

@router.get("/list")
async def get_whitelist(db: Session = Depends(get_db)):
    """获取域名白名单列表"""
    try:
        whitelists = db.query(DomainWhitelist).order_by(
            DomainWhitelist.created_at.desc()
        ).all()
        
        return {
            "success": True,
            "data": [item.to_dict() for item in whitelists]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取白名单失败: {str(e)}")

@router.post("/add")
async def add_whitelist(
    whitelist_data: DomainWhitelistCreate,
    db: Session = Depends(get_db)
):
    """添加域名白名单"""
    try:
        # 检查是否已存在相同的域名模式
        existing = db.query(DomainWhitelist).filter(
            DomainWhitelist.domain_pattern == whitelist_data.domain_pattern
        ).first()
        
        if existing:
            raise HTTPException(status_code=400, detail="该域名模式已存在")
        
        # 创建新的白名单记录
        whitelist = DomainWhitelist(
            domain_pattern=whitelist_data.domain_pattern,
            description=whitelist_data.description,
            is_enabled=whitelist_data.is_enabled
        )
        
        db.add(whitelist)
        db.commit()
        db.refresh(whitelist)
        
        # 通知代理服务刷新白名单
        from app.services.proxy_service import proxy_service
        proxy_service.refresh_whitelist_cache()
        
        return {
            "success": True,
            "message": "添加成功",
            "data": whitelist.to_dict()
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"添加失败: {str(e)}")

@router.put("/{whitelist_id}")
async def update_whitelist(
    whitelist_id: int,
    whitelist_data: DomainWhitelistUpdate,
    db: Session = Depends(get_db)
):
    """更新域名白名单"""
    try:
        whitelist = db.query(DomainWhitelist).filter(
            DomainWhitelist.id == whitelist_id
        ).first()
        
        if not whitelist:
            raise HTTPException(status_code=404, detail="白名单记录不存在")
        
        # 更新字段
        if whitelist_data.domain_pattern is not None:
            # 检查新的域名模式是否已存在
            existing = db.query(DomainWhitelist).filter(
                DomainWhitelist.domain_pattern == whitelist_data.domain_pattern,
                DomainWhitelist.id != whitelist_id
            ).first()
            if existing:
                raise HTTPException(status_code=400, detail="该域名模式已存在")
            whitelist.domain_pattern = whitelist_data.domain_pattern
        
        if whitelist_data.description is not None:
            whitelist.description = whitelist_data.description
        
        if whitelist_data.is_enabled is not None:
            whitelist.is_enabled = whitelist_data.is_enabled
        
        db.commit()
        db.refresh(whitelist)
        
        # 通知代理服务刷新白名单
        from app.services.proxy_service import proxy_service
        proxy_service.refresh_whitelist_cache()
        
        return {
            "success": True,
            "message": "更新成功",
            "data": whitelist.to_dict()
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")

@router.delete("/{whitelist_id}")
async def delete_whitelist(whitelist_id: int, db: Session = Depends(get_db)):
    """删除域名白名单"""
    try:
        whitelist = db.query(DomainWhitelist).filter(
            DomainWhitelist.id == whitelist_id
        ).first()
        
        if not whitelist:
            raise HTTPException(status_code=404, detail="白名单记录不存在")
        
        db.delete(whitelist)
        db.commit()
        
        # 通知代理服务刷新白名单
        from app.services.proxy_service import proxy_service
        proxy_service.refresh_whitelist_cache()
        
        return {
            "success": True,
            "message": "删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")

@router.post("/test-domain")
async def test_domain_match(
    data: Dict[str, str],
    db: Session = Depends(get_db)
):
    """测试域名是否匹配白名单"""
    try:
        domain = data.get("domain", "")
        if not domain:
            raise HTTPException(status_code=400, detail="域名不能为空")
        
        # 获取启用的白名单
        whitelists = db.query(DomainWhitelist).filter(
            DomainWhitelist.is_enabled == True
        ).all()
        
        matched_patterns = []
        for whitelist in whitelists:
            if fnmatch.fnmatch(domain, whitelist.domain_pattern):
                matched_patterns.append({
                    "id": whitelist.id,
                    "pattern": whitelist.domain_pattern,
                    "description": whitelist.description
                })
        
        return {
            "success": True,
            "data": {
                "domain": domain,
                "is_matched": len(matched_patterns) > 0,
                "matched_patterns": matched_patterns
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"测试失败: {str(e)}")

@router.post("/batch-save-requests")
async def batch_save_requests(
    data: Dict[str, Any],
    db: Session = Depends(get_db)
):
    """批量保存请求到数据库"""
    try:
        from app.services.proxy_service import proxy_service
        from app.models.request import Request
        
        # 获取要保存的请求ID列表
        request_ids = data.get("request_ids", [])
        if not request_ids:
            # 如果没有指定ID，保存所有内存中的请求
            memory_requests = proxy_service.get_requests()
        else:
            # 根据ID筛选请求
            memory_requests = [
                req for req in proxy_service.get_requests() 
                if req.get("id") in request_ids
            ]
        
        if not memory_requests:
            return {
                "success": True,
                "message": "没有要保存的请求",
                "data": {"saved_count": 0}
            }
        
        saved_count = 0
        for request_data in memory_requests:
            try:
                # 检查是否已存在
                existing = db.query(Request).filter(
                    Request.url == request_data["url"],
                    Request.method == request_data["method"]
                ).first()
                
                if not existing:
                    db_request = Request(
                        project_id=1,
                        method=request_data["method"],
                        url=request_data["url"],
                        domain=request_data.get("domain", ""),
                        path=request_data.get("path", ""),
                        headers=request_data.get("headers", {}),
                        request_body=request_data.get("request_body", ""),
                        response_status=request_data.get("response_status"),
                        response_headers=request_data.get("response_headers", {}),
                        response_body=request_data.get("response_body", ""),
                        response_time=request_data.get("response_time")
                    )
                    db.add(db_request)
                    saved_count += 1
            except Exception as e:
                print(f"Error saving request {request_data.get('id')}: {e}")
                continue
        
        db.commit()
        
        return {
            "success": True,
            "message": f"成功保存 {saved_count} 个请求",
            "data": {"saved_count": saved_count}
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"批量保存失败: {str(e)}")

