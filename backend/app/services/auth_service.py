import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from app.models.user import User, UserSession
from app.models.project import Project, allocate_project_id
import logging

logger = logging.getLogger(__name__)

class AuthService:
    """认证服务"""
    
    def __init__(self):
        self.token_expire_hours = 24  # Token过期时间（小时）
        self.refresh_token_expire_days = 7  # 刷新Token过期时间（天）
    
    async def login(self, username: str, password: str, db: Session) -> Dict[str, Any]:
        return {"success": False, "message": "本地开发版不提供组织账号登录。"}

    async def _local_auth_login(self, username: str, password: str, db: Session) -> Dict[str, Any]:
        """
        开发模式本地认证
        """
        try:
            # 查找或创建用户
            user = db.query(User).filter(User.username == username).first()
            
            if not user:
                # 创建新用户
                user = User(
                    username=username,
                    display_name=f"开发用户-{username}",
                    email=f"{username}@dev.local",
                    avatar_url=None,
                    is_active=1,
                    last_login_at=datetime.now()
                )
                db.add(user)
                db.commit()
                db.refresh(user)
            else:
                # 更新最后登录时间
                user.last_login_at = datetime.now()
                user.is_active = 1
                db.commit()
            
            # 创建会话
            session = await self._create_session(user.id, db)
            
            # 为用户创建默认项目（如果不存在）
            await self._ensure_default_project(user.id, db)
            
            return {
                "success": True,
                "message": "登录成功（开发模式）",
                "data": {
                    "user": {
                        "id": user.id,
                        "username": user.username,
                        "display_name": user.display_name,
                        "email": user.email,
                        "avatar_url": user.avatar_url
                    },
                    "token": session.plain_token,
                    "refresh_token": session.plain_refresh_token,
                    "expires_at": session.expires_at.isoformat()
                }
            }
            
        except Exception as e:
            logger.error(f"Local auth error: {e}")
            return {
                "success": False,
                "message": "本地认证失败"
            }
    
    async def _create_session(self, user_id: int, db: Session) -> UserSession:
        """
        创建用户会话
        """
        # 生成token
        token = self._generate_token()
        refresh_token = self._generate_token()
        
        # 计算过期时间
        expires_at = datetime.now() + timedelta(hours=self.token_expire_hours)
        refresh_expires_at = datetime.now() + timedelta(days=self.refresh_token_expire_days)
        
        # 创建会话记录
        session = UserSession(
            user_id=user_id,
            token_hash=self._hash_token(token),
            refresh_token_hash=self._hash_token(refresh_token),
            expires_at=expires_at,
            refresh_expires_at=refresh_expires_at,
            is_active=1
        )
        
        db.add(session)
        db.commit()
        db.refresh(session)
        
        # 明文 token 仅用于本次响应，数据库字段始终保留 hash，避免后续 flush 污染会话。
        session.plain_token = token
        session.plain_refresh_token = refresh_token
        
        return session

    async def refresh_session(self, refresh_token: str, db: Session) -> Dict[str, Any]:
        """
        使用刷新 token 轮换访问 token 和刷新 token。
        """
        try:
            refresh_hash = self._hash_token(refresh_token)
            session = db.query(UserSession).filter(
                UserSession.refresh_token_hash == refresh_hash,
                UserSession.is_active == 1,
            ).first()

            if not session:
                return {
                    "success": False,
                    "message": "刷新凭证无效，请重新登录"
                }

            now = datetime.now()
            refresh_expires_at = session.refresh_expires_at
            if refresh_expires_at is None and session.created_at:
                refresh_expires_at = session.created_at + timedelta(days=self.refresh_token_expire_days)

            if refresh_expires_at is not None and refresh_expires_at <= now:
                session.is_active = 0
                db.commit()
                return {
                    "success": False,
                    "message": "登录已过期，请重新登录"
                }

            user = db.query(User).filter(User.id == session.user_id, User.is_active == 1).first()
            if not user:
                session.is_active = 0
                db.commit()
                return {
                    "success": False,
                    "message": "用户不可用，请重新登录"
                }

            token = self._generate_token()
            new_refresh_token = self._generate_token()
            session.token_hash = self._hash_token(token)
            session.refresh_token_hash = self._hash_token(new_refresh_token)
            session.expires_at = now + timedelta(hours=self.token_expire_hours)
            session.refresh_expires_at = now + timedelta(days=self.refresh_token_expire_days)
            session.is_active = 1
            db.commit()
            db.refresh(session)

            return {
                "success": True,
                "message": "Token刷新成功",
                "data": {
                    "user": {
                        "id": user.id,
                        "username": user.username,
                        "display_name": user.display_name,
                        "email": user.email,
                        "avatar_url": user.avatar_url
                    },
                    "token": token,
                    "refresh_token": new_refresh_token,
                    "expires_at": session.expires_at.isoformat()
                }
            }

        except Exception as e:
            db.rollback()
            logger.error(f"Refresh session error: {e}")
            return {
                "success": False,
                "message": "Token刷新失败"
            }
    
    async def _ensure_default_project(self, user_id: int, db: Session):
        """
        确保用户有默认项目
        """
        # 检查是否已有项目
        existing_project = db.query(Project).filter(
            Project.user_id == user_id,
            Project.name == "默认项目"
        ).first()
        
        if not existing_project:
            # 创建默认项目
            default_project = Project(
                id=allocate_project_id(db),
                user_id=user_id,
                name="默认项目",
                description="系统自动创建的默认项目",
                status=1
            )
            db.add(default_project)
            db.commit()
            db.refresh(default_project)
            
            # 创建默认环境 - 已移除环境管理功能
            # 默认项目创建完成，不再创建关联的环境
    
    def _generate_token(self) -> str:
        """
        生成随机token
        """
        return secrets.token_urlsafe(32)
    
    def _hash_token(self, token: str) -> str:
        """
        对token进行哈希
        """
        return hashlib.sha256(token.encode()).hexdigest()
    
    def verify_token(self, token: str, db: Session) -> Optional[User]:
        """
        验证token并返回用户
        """
        token_hash = self._hash_token(token)
        
        # 使用join查询，一次性获取用户信息，减少N+1查询
        result = db.query(UserSession, User).join(User).filter(
            UserSession.token_hash == token_hash,
            UserSession.is_active == 1,
            UserSession.expires_at > datetime.now()
        ).first()
        
        if result:
            session, user = result
            return user
        return None
    
    def logout(self, token: str, db: Session) -> bool:
        """
        用户登出
        """
        token_hash = self._hash_token(token)
        
        session = db.query(UserSession).filter(
            UserSession.token_hash == token_hash
        ).first()
        
        if session:
            session.is_active = 0
            db.commit()
            return True
        return False

# 创建全局认证服务实例
auth_service = AuthService()
