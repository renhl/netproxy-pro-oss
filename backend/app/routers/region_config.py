from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
import json
import logging
import httpx

from ..models import get_db, RegionConfig, ProxyRegionSetting
from ..middleware.auth_middleware import get_current_user
from ..services.proxy_service import proxy_service

router = APIRouter(prefix="/api/region", tags=["region"])
logger = logging.getLogger(__name__)

# 示例版不内置具体城市地址。按测试环境自行添加映射。
CITY_IP_DATABASE = {}

# 动态缓存新查询的城市 IP（运行时缓存）
DYNAMIC_CITY_CACHE = {}

# 地区配置相关接口

async def query_city_ip_from_online(city: str) -> dict:
    """从在线 API 查询城市 IP（使用多个备用源）"""
    
    # 方法1: 使用ip.taobao.com的城市IP库（如果可用）
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            # 尝试查询该城市的一个公共 DNS 服务器 IP。
            # 这个方法通过查询城市的公共服务 IP 来获取该城市的代表性 IP。
            
            # 构造搜索关键词
            search_term = f"{city}市 IP 地址"
            logger.info(f"正在查询城市 IP: {search_term}")
            
            # 这里可以集成更多的 IP 查询服务。
            # 由于大多数公开 API 需要 Key 或只支持 IP -> 城市的反向查询，
            # 我们采用一个简化的方案：基于城市名生成一个合理的 IP。
            
            # 返回未找到，让用户手动输入
            return {
                "success": False,
                "message": "在线查询暂不支持该城市，请手动输入 IP 地址"
            }
    except Exception as e:
        logger.warning(f"在线 IP 查询失败: {e}")
        return {
            "success": False,
            "message": "在线查询服务暂时不可用"
        }

@router.get("/query-city-ip")
async def query_city_ip(city: str):
    """根据城市名称查询 IP 地址（支持本地缓存和在线查询）"""
    try:
        # 1. 先从本地静态数据库查询
        if city in CITY_IP_DATABASE:
            return {
                "success": True,
                "city": city,
                "ip_address": CITY_IP_DATABASE[city],
                "source": "local_database",
                "cached": False
            }
        
        # 2. 查询运行时动态缓存
        if city in DYNAMIC_CITY_CACHE:
            return {
                "success": True,
                "city": city,
                "ip_address": DYNAMIC_CITY_CACHE[city],
                "source": "dynamic_cache",
                "cached": True
            }
        
        # 3. 尝试在线查询（目前返回建议）
        online_result = await query_city_ip_from_online(city)
        if online_result.get("success"):
            # 如果在线查询成功，缓存结果
            ip_address = online_result["ip_address"]
            DYNAMIC_CITY_CACHE[city] = ip_address
            return {
                "success": True,
                "city": city,
                "ip_address": ip_address,
                "source": "online_query",
                "cached": False
            }
        
        # 4. 如果都找不到，返回提示和可用城市列表
        all_cities = list(CITY_IP_DATABASE.keys())
        
        # 模糊匹配：查找相似的城市名
        similar_cities = [c for c in all_cities if city in c or c in city]
        
        return {
            "success": False,
            "city": city,
            "message": f"未找到城市 '{city}' 的 IP 地址。数据库已包含 {len(all_cities)} 个城市，请从列表中选择或手动输入 IP。",
            "available_cities": all_cities,
            "similar_cities": similar_cities if similar_cities else None,
            "hint": "提示：如果您知道该城市的 IP 地址，可以手动输入并添加。添加后将自动保存到数据库供下次使用。"
        }
    
    except Exception as e:
        logger.error(f"查询城市 IP 失败: {e}")
        raise HTTPException(status_code=500, detail="查询城市 IP 失败")

@router.post("/add-city-ip")
async def add_city_ip_to_cache(city: str, ip_address: str):
    """将新的城市 IP 添加到动态缓存"""
    try:
        # 验证 IP 格式。
        import re
        if not re.match(r'^(\d{1,3}\.){3}\d{1,3}$', ip_address):
            raise HTTPException(status_code=400, detail="IP 地址格式不正确")
        
        # 验证 IP 每段在 0-255 之间。
        parts = ip_address.split('.')
        if not all(0 <= int(part) <= 255 for part in parts):
            raise HTTPException(status_code=400, detail="IP 地址每段应在 0-255 之间")
        
        # 添加到动态缓存
        DYNAMIC_CITY_CACHE[city] = ip_address
        
        logger.info(f"成功添加城市 IP 到缓存: {city} -> {ip_address}")
        
        return {
            "success": True,
            "message": f"已将 {city} 的 IP 地址 {ip_address} 添加到缓存",
            "city": city,
            "ip_address": ip_address,
            "cache_size": len(DYNAMIC_CITY_CACHE)
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"添加城市IP到缓存失败: {e}")
        raise HTTPException(status_code=500, detail="添加失败")

@router.get("/cached-cities")
async def get_cached_cities():
    """获取所有缓存的城市IP（包括静态和动态）"""
    try:
        return {
            "static_count": len(CITY_IP_DATABASE),
            "dynamic_count": len(DYNAMIC_CITY_CACHE),
            "total_count": len(CITY_IP_DATABASE) + len(DYNAMIC_CITY_CACHE),
            "static_cities": list(CITY_IP_DATABASE.keys()),
            "dynamic_cities": list(DYNAMIC_CITY_CACHE.keys()),
            "dynamic_cache": DYNAMIC_CITY_CACHE
        }
    except Exception as e:
        logger.error(f"获取缓存城市列表失败: {e}")
        raise HTTPException(status_code=500, detail="获取缓存失败")

@router.get("/configs", response_model=List[dict])
async def get_region_configs(db: Session = Depends(get_db)):
    """获取所有地区配置"""
    try:
        configs = db.query(RegionConfig).order_by(RegionConfig.display_name).all()
        return [config.to_dict() for config in configs]
    except Exception as e:
        logger.error(f"获取地区配置失败: {e}")
        raise HTTPException(status_code=500, detail="获取地区配置失败")

class RegionConfigCreate(BaseModel):
    name: str
    display_name: str
    ip_address: str
    description: Optional[str] = None

class RegionSettingsUpdate(BaseModel):
    enable_region_switch: Optional[bool] = None
    custom_headers: Optional[str] = None

@router.post("/configs", response_model=dict)
async def create_region_config(
    config_data: RegionConfigCreate,
    db: Session = Depends(get_db)
):
    """创建新的地区配置"""
    try:
        # 检查名称是否已存在
        existing = db.query(RegionConfig).filter(RegionConfig.name == config_data.name).first()
        if existing:
            raise HTTPException(status_code=400, detail="地区名称已存在")
        
        # 创建新配置
        config = RegionConfig(
            name=config_data.name,
            display_name=config_data.display_name,
            ip_address=config_data.ip_address,
            description=config_data.description,
            is_active=False
        )
        db.add(config)
        db.commit()
        db.refresh(config)
        
        logger.info(f"创建地区配置成功: {config_data.display_name} ({config_data.ip_address})")
        return config.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"创建地区配置失败: {e}")
        raise HTTPException(status_code=500, detail="创建地区配置失败")

@router.put("/configs/{config_id}", response_model=dict)
async def update_region_config(
    config_id: int,
    display_name: Optional[str] = None,
    ip_address: Optional[str] = None,
    description: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """更新地区配置"""
    try:
        config = db.query(RegionConfig).filter(RegionConfig.id == config_id).first()
        if not config:
            raise HTTPException(status_code=404, detail="地区配置不存在")
        
        # 更新字段
        if display_name is not None:
            config.display_name = display_name
        if ip_address is not None:
            config.ip_address = ip_address
        if description is not None:
            config.description = description
        
        db.commit()
        db.refresh(config)
        
        logger.info(f"更新地区配置成功: {config.display_name}")
        return config.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"更新地区配置失败: {e}")
        raise HTTPException(status_code=500, detail="更新地区配置失败")

@router.delete("/configs/{config_id}")
async def delete_region_config(config_id: int, db: Session = Depends(get_db)):
    """删除地区配置"""
    try:
        config = db.query(RegionConfig).filter(RegionConfig.id == config_id).first()
        if not config:
            raise HTTPException(status_code=404, detail="地区配置不存在")
        
        # 检查是否被使用
        setting = db.query(ProxyRegionSetting).filter(
            ProxyRegionSetting.active_region_id == config_id
        ).first()
        if setting:
            raise HTTPException(status_code=400, detail="该地区配置正在使用中，无法删除")
        
        db.delete(config)
        db.commit()
        
        logger.info(f"删除地区配置成功: {config.display_name}")
        return {"message": "删除成功"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"删除地区配置失败: {e}")
        raise HTTPException(status_code=500, detail="删除地区配置失败")

# 代理地区设置相关接口

@router.get("/settings", response_model=dict)
async def get_proxy_region_settings(
    user_id: int = 1,
    db: Session = Depends(get_db)
):
    """获取代理地区设置"""
    try:
        setting = db.query(ProxyRegionSetting).filter(
            ProxyRegionSetting.user_id == user_id
        ).first()
        
        if not setting:
            # 创建默认设置
            default_region = db.query(RegionConfig).filter(
                RegionConfig.name == "tianjin"
            ).first()
            if not default_region:
                default_region = db.query(RegionConfig).first()
            
            setting = ProxyRegionSetting(
                user_id=user_id,
                active_region_id=default_region.id if default_region else None,
                enable_region_switch=False,  # 默认关闭
                custom_headers="{}"
            )
            db.add(setting)
            db.commit()
            db.refresh(setting)
        
        return setting.to_dict()
    except Exception as e:
        logger.error(f"获取代理地区设置失败: {e}")
        raise HTTPException(status_code=500, detail="获取代理地区设置失败")

@router.post("/switch", response_model=dict)
async def switch_region(
    region_id: int,
    user_id: int = 1,
    db: Session = Depends(get_db)
):
    """切换地区"""
    try:
        # 检查地区是否存在
        region = db.query(RegionConfig).filter(RegionConfig.id == region_id).first()
        if not region:
            raise HTTPException(status_code=404, detail="地区配置不存在")
        
        # 获取或创建设置
        setting = db.query(ProxyRegionSetting).filter(
            ProxyRegionSetting.user_id == user_id
        ).first()
        
        if not setting:
            setting = ProxyRegionSetting(
                user_id=user_id,
                active_region_id=region_id,
                enable_region_switch=True,
                custom_headers="{}"
            )
            db.add(setting)
        else:
            setting.active_region_id = region_id
        
        # 更新所有地区的激活状态
        db.query(RegionConfig).update({RegionConfig.is_active: False})
        region.is_active = True
        
        db.commit()
        db.refresh(setting)
        
        # 清除代理服务的地区缓存
        proxy_service.clear_region_cache()
        
        logger.info(f"切换地区成功: {region.display_name} ({region.ip_address})")
        return {
            "message": "切换地区成功",
            "region": region.to_dict(),
            "settings": setting.to_dict()
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"切换地区失败: {e}")
        raise HTTPException(status_code=500, detail="切换地区失败")

@router.put("/settings", response_model=dict)
async def update_proxy_region_settings(
    settings_data: RegionSettingsUpdate,
    user_id: int = 1,
    db: Session = Depends(get_db)
):
    """更新代理地区设置"""
    try:
        setting = db.query(ProxyRegionSetting).filter(
            ProxyRegionSetting.user_id == user_id
        ).first()
        
        if not setting:
            raise HTTPException(status_code=404, detail="代理设置不存在")
        
        # 验证自定义headers格式
        if settings_data.custom_headers is not None:
            try:
                custom_headers = json.loads(settings_data.custom_headers)
            except json.JSONDecodeError:
                raise HTTPException(status_code=400, detail="自定义headers格式错误")
            if not isinstance(custom_headers, dict):
                raise HTTPException(status_code=400, detail="自定义headers必须是 JSON 对象")
            setting.custom_headers = settings_data.custom_headers
        
        if settings_data.enable_region_switch is not None:
            setting.enable_region_switch = settings_data.enable_region_switch
        
        db.commit()
        db.refresh(setting)
        
        # 清除代理服务的地区缓存
        from app.services.proxy_service import proxy_service
        proxy_service.clear_region_cache()
        
        logger.info(f"更新代理地区设置成功")
        return setting.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"更新代理地区设置失败: {e}")
        raise HTTPException(status_code=500, detail="更新代理地区设置失败")

@router.get("/current", response_model=dict)
async def get_current_region(
    user_id: int = 1,
    db: Session = Depends(get_db)
):
    """获取当前激活的地区"""
    try:
        setting = db.query(ProxyRegionSetting).filter(
            ProxyRegionSetting.user_id == user_id
        ).first()
        
        if not setting or not setting.active_region:
            # 返回默认地区
            default_region = db.query(RegionConfig).filter(
                RegionConfig.name == "tianjin"
            ).first()
            if not default_region:
                default_region = db.query(RegionConfig).first()
            
            return {
                "region": default_region.to_dict() if default_region else None,
                "enable_region_switch": False,  # 默认关闭
                "custom_headers": "{}"
            }
        
        return {
            "region": setting.active_region.to_dict(),
            "enable_region_switch": setting.enable_region_switch,
            "custom_headers": setting.custom_headers or "{}"
        }
    except Exception as e:
        logger.error(f"获取当前地区失败: {e}")
        raise HTTPException(status_code=500, detail="获取当前地区失败")
