import asyncio
import threading
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from mitmproxy import master, options
from mitmproxy.tools.dump import DumpMaster
from app.models.user import User
from app.models.user_proxy import UserProxyConfig
from app.utils.cert_manager import cert_manager
import logging

logger = logging.getLogger(__name__)

class UserProxyService:
    """用户代理服务管理器"""
    
    def __init__(self):
        self.user_proxies: Dict[int, Dict] = {}  # {user_id: {port: int, master: DumpMaster, thread: Thread}}
        self.port_allocator = PortAllocator()
    
    def get_user_proxy_config(self, user_id: int, db: Session) -> Optional[UserProxyConfig]:
        """获取用户代理配置"""
        return db.query(UserProxyConfig).filter(UserProxyConfig.user_id == user_id).first()
    
    def create_user_proxy_config(self, user_id: int, db: Session) -> UserProxyConfig:
        """为用户创建代理配置"""
        # 检查用户是否已有代理配置
        existing_config = self.get_user_proxy_config(user_id, db)
        if existing_config:
            logger.info(f"User {user_id} already has proxy config on port {existing_config.proxy_port}")
            return existing_config
        
        # 分配一个可用端口
        port = self.port_allocator.allocate_port(db)
        
        # 创建代理配置
        proxy_config = UserProxyConfig(
            user_id=user_id,
            proxy_port=port,
            is_running=False
        )
        
        db.add(proxy_config)
        db.commit()
        db.refresh(proxy_config)
        
        logger.info(f"Created proxy config for user {user_id} on port {port}")
        return proxy_config
    
    def start_user_proxy(self, user_id: int, db: Session) -> Dict:
        """启动用户代理服务"""
        try:
            logger.info(f"Starting proxy for user {user_id}")
            # 获取或创建用户代理配置
            proxy_config = self.get_user_proxy_config(user_id, db)
            if not proxy_config:
                logger.info(f"Creating new proxy config for user {user_id}")
                proxy_config = self.create_user_proxy_config(user_id, db)
            
            logger.info(f"Proxy config for user {user_id}: port={proxy_config.proxy_port}, running={proxy_config.is_running}")
            
            # 检查是否已经在运行
            if proxy_config.is_running:
                logger.info(f"Proxy already running for user {user_id} on port {proxy_config.proxy_port}")
                return {
                    "success": True,
                    "message": f"代理服务已在端口 {proxy_config.proxy_port} 运行",
                    "port": proxy_config.proxy_port
                }
            
            # 确保证书存在
            logger.info(f"Ensuring certificates exist for user {user_id}")
            cert_manager.ensure_certificates_exist()
            
            # 配置 mitmproxy 选项
            logger.info(f"Configuring mitmproxy options for user {user_id}, port {proxy_config.proxy_port}")
            opts = options.Options(
                listen_host="0.0.0.0",  # 监听所有网络接口，允许移动端连接
                listen_port=proxy_config.proxy_port,
                ssl_insecure=True
            )
            # 设置证书目录
            opts.confdir = str(cert_manager.cert_dir)
            logger.info(f"Certificate directory set to: {cert_manager.cert_dir}")
            
            # 在新线程中创建和运行代理
            proxy_thread = threading.Thread(
                target=self._run_user_proxy,
                args=(user_id, opts),
                daemon=True
            )
            logger.info(f"Starting proxy thread for user {user_id}")
            proxy_thread.start()
            logger.info(f"Proxy thread started for user {user_id}")
            
            # 等待一下让线程启动
            import time
            time.sleep(0.1)
            
            # 存储代理实例信息
            self.user_proxies[user_id] = {
                "port": proxy_config.proxy_port,
                "thread": proxy_thread
            }
            
            # 更新数据库状态
            proxy_config.is_running = True
            proxy_config.last_started_at = func.now()
            db.commit()
            
            logger.info(f"Started proxy for user {user_id} on port {proxy_config.proxy_port}")
            
            return {
                "success": True,
                "message": f"代理服务已启动，端口: {proxy_config.proxy_port}",
                "port": proxy_config.proxy_port
            }
            
        except Exception as e:
            logger.error(f"Error starting proxy for user {user_id}: {e}")
            return {
                "success": False,
                "message": f"启动代理失败: {str(e)}"
            }
    
    def stop_user_proxy(self, user_id: int, db: Session) -> Dict:
        """停止用户代理服务"""
        try:
            # 获取用户代理配置
            proxy_config = self.get_user_proxy_config(user_id, db)
            if not proxy_config:
                return {
                    "success": False,
                    "message": "用户代理配置不存在"
                }
            
            # 检查是否在运行
            if not proxy_config.is_running:
                return {
                    "success": True,
                    "message": "代理服务未运行"
                }
            
            # 停止代理实例
            if user_id in self.user_proxies:
                # 由于代理在独立线程中运行，我们只能标记为停止
                # 实际的停止需要等待线程自然结束
                del self.user_proxies[user_id]
            
            # 更新数据库状态
            proxy_config.is_running = False
            proxy_config.last_stopped_at = func.now()
            db.commit()
            
            logger.info(f"Stopped proxy for user {user_id} on port {proxy_config.proxy_port}")
            
            return {
                "success": True,
                "message": f"代理服务已停止，端口: {proxy_config.proxy_port}",
                "port": proxy_config.proxy_port
            }
            
        except Exception as e:
            logger.error(f"Error stopping proxy for user {user_id}: {e}")
            return {
                "success": False,
                "message": f"停止代理失败: {str(e)}"
            }
    
    def get_user_proxy_status(self, user_id: int, db: Session) -> Dict:
        """获取用户代理状态"""
        proxy_config = self.get_user_proxy_config(user_id, db)
        if not proxy_config:
            return {
                "success": False,
                "message": "用户代理配置不存在"
            }
        
        return {
            "success": True,
            "message": "获取代理状态成功",
            "is_running": bool(proxy_config.is_running),
            "port": proxy_config.proxy_port,
            "last_started_at": proxy_config.last_started_at.isoformat() if proxy_config.last_started_at else None,
            "last_stopped_at": proxy_config.last_stopped_at.isoformat() if proxy_config.last_stopped_at else None
        }
    
    def get_all_proxy_status(self, db: Session) -> List[Dict]:
        """获取所有用户的代理状态（管理员功能）"""
        proxy_configs = db.query(UserProxyConfig).join(User).all()
        
        result = []
        for config in proxy_configs:
            result.append({
                "user_id": config.user_id,
                "username": config.user.username,
                "display_name": config.user.display_name,
                "port": config.proxy_port,
                "is_running": bool(config.is_running),
                "last_started_at": config.last_started_at.isoformat() if config.last_started_at else None,
                "last_stopped_at": config.last_stopped_at.isoformat() if config.last_stopped_at else None
            })
        
        return result
    
    def check_and_fix_port_conflicts(self, db: Session) -> Dict:
        """检查并修复端口冲突"""
        try:
            # 查找重复端口
            from sqlalchemy import func
            duplicate_ports = db.query(
                UserProxyConfig.proxy_port,
                func.count(UserProxyConfig.id).label('count')
            ).group_by(UserProxyConfig.proxy_port).having(func.count(UserProxyConfig.id) > 1).all()
            
            conflicts_fixed = 0
            conflicts_info = []
            
            for port, count in duplicate_ports:
                # 获取使用该端口的所有配置
                configs = db.query(UserProxyConfig).filter(UserProxyConfig.proxy_port == port).all()
                
                # 保留第一个配置，为其他配置分配新端口
                for i, config in enumerate(configs[1:], 1):
                    try:
                        new_port = self.port_allocator.allocate_port(db)
                        old_port = config.proxy_port
                        config.proxy_port = new_port
                        config.is_running = False  # 重置运行状态
                        db.commit()
                        
                        conflicts_fixed += 1
                        conflicts_info.append({
                            "user_id": config.user_id,
                            "username": config.user.username,
                            "old_port": old_port,
                            "new_port": new_port
                        })
                        
                        logger.warning(f"Fixed port conflict: User {config.user_id} moved from port {old_port} to {new_port}")
                        
                    except Exception as e:
                        logger.error(f"Failed to fix port conflict for user {config.user_id}: {e}")
            
            return {
                "success": True,
                "conflicts_found": len(duplicate_ports),
                "conflicts_fixed": conflicts_fixed,
                "conflicts_info": conflicts_info
            }
            
        except Exception as e:
            logger.error(f"Error checking port conflicts: {e}")
            return {
                "success": False,
                "message": f"检查端口冲突失败: {str(e)}"
            }
    
    def _run_user_proxy(self, user_id: int, opts: options.Options):
        """运行用户代理服务"""
        try:
            logger.info(f"Running proxy for user {user_id}")
            # 在异步线程中创建和运行代理
            asyncio.run(self._async_run_proxy(user_id, opts))
        except Exception as e:
            logger.error(f"Error running proxy for user {user_id}: {e}")
            # 清理状态
            if user_id in self.user_proxies:
                del self.user_proxies[user_id]
    
    async def _async_run_proxy(self, user_id: int, opts: options.Options):
        """异步运行代理"""
        try:
            # 创建代理主实例
            master_instance = DumpMaster(opts)
            logger.info(f"Created proxy master for user {user_id}")
            
            # 运行代理
            await master_instance.run()
        except Exception as e:
            logger.error(f"Error in async proxy for user {user_id}: {e}")
            raise

class PortAllocator:
    """基于数据库的端口分配器"""
    
    def __init__(self):
        self.base_port = 8080
        self.max_port = 8099
    
    def allocate_port(self, db: Session) -> int:
        """从数据库分配一个可用端口"""
        # 获取所有已使用的端口
        used_ports = db.query(UserProxyConfig.proxy_port).all()
        used_ports_set = {port[0] for port in used_ports}
        
        # 查找可用端口
        for port in range(self.base_port, self.max_port + 1):
            if port not in used_ports_set:
                return port
        
        raise Exception(f"没有可用的端口，端口范围 {self.base_port}-{self.max_port} 已满")
    
    def is_port_available(self, port: int, db: Session) -> bool:
        """检查端口是否可用"""
        existing = db.query(UserProxyConfig).filter(UserProxyConfig.proxy_port == port).first()
        return existing is None
    
    def release_port(self, port: int, db: Session):
        """释放端口（删除用户代理配置）"""
        config = db.query(UserProxyConfig).filter(UserProxyConfig.proxy_port == port).first()
        if config:
            db.delete(config)
            db.commit()
            logger.info(f"Released port {port}")

# 全局用户代理服务实例
user_proxy_service = UserProxyService()
