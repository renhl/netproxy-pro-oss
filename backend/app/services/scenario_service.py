import asyncio
import json
import time
import uuid
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import desc
import httpx
import difflib

from app.models.scenario import Scenario, ScenarioRecording, ScenarioExecution, ScenarioRequest
from app.models.database import SessionLocal
from app.services.websocket_manager import websocket_manager

logger = logging.getLogger(__name__)

_REPLAY_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
}


class ScenarioService:
    """场景测试服务"""
    
    def __init__(self):
        self.websocket_manager = websocket_manager
        self.recording_sessions: Dict[int, Dict] = {}  # 活跃的录制会话
        self.execution_sessions: Dict[int, Dict] = {}  # 活跃的执行会话

    def _broadcast_event(self, message: Dict[str, Any]) -> None:
        """Broadcast from either FastAPI's event-loop thread or mitmproxy's worker thread."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.websocket_manager.broadcast(message))
            return
        except RuntimeError:
            pass

        try:
            from app.services.proxy_service import get_main_event_loop

            loop = get_main_event_loop()
            if loop and loop.is_running():
                self.websocket_manager.broadcast_threadsafe(message, loop)
        except Exception as exc:
            logger.debug("Scenario WebSocket broadcast skipped: %s", exc)

    @staticmethod
    def _headers_for_replay(headers: Any) -> Dict[str, str]:
        """Normalize recorded headers for a real replay request."""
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
    
    # ==================== 场景管理 ====================
    
    def create_scenario(self, db: Session, name: str, description: str = None, 
                       created_by: int = None, recording_config: Dict = None, 
                       replay_config: Dict = None) -> Scenario:
        """创建测试场景"""
        scenario = Scenario(
            name=name,
            description=description,
            created_by=created_by,
            recording_config=recording_config or {},
            replay_config=replay_config or {}
        )
        db.add(scenario)
        db.commit()
        db.refresh(scenario)
        return scenario
    
    def get_scenarios(self, db: Session, skip: int = 0, limit: int = 100) -> List[Scenario]:
        """获取场景列表"""
        return db.query(Scenario).filter(Scenario.is_active == True)\
                 .order_by(desc(Scenario.created_at))\
                 .offset(skip).limit(limit).all()
    
    def get_scenario(self, db: Session, scenario_id: int) -> Optional[Scenario]:
        """获取单个场景"""
        return db.query(Scenario).filter(
            Scenario.id == scenario_id, 
            Scenario.is_active == True
        ).first()
    
    def update_scenario(self, db: Session, scenario_id: int, **kwargs) -> Optional[Scenario]:
        """更新场景"""
        scenario = self.get_scenario(db, scenario_id)
        if not scenario:
            return None
        
        for key, value in kwargs.items():
            if hasattr(scenario, key):
                setattr(scenario, key, value)
        
        scenario.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(scenario)
        return scenario
    
    def delete_scenario(self, db: Session, scenario_id: int) -> bool:
        """删除场景（软删除）"""
        scenario = self.get_scenario(db, scenario_id)
        if not scenario:
            return False
        
        scenario.is_active = False
        scenario.updated_at = datetime.utcnow()
        db.commit()
        return True
    
    # ==================== 录制管理 ====================
    
    def start_recording(self, db: Session, scenario_id: int, name: str, 
                       description: str = None, filters: Dict = None) -> Optional[ScenarioRecording]:
        """开始录制"""
        scenario = self.get_scenario(db, scenario_id)
        if not scenario:
            return None
        
        # 检查是否已有活跃录制
        if scenario_id in self.recording_sessions:
            raise ValueError("该场景已有活跃的录制会话")
        
        # 创建录制记录
        recording = ScenarioRecording(
            scenario_id=scenario_id,
            name=name,
            description=description,
            status="recording",
            started_at=datetime.utcnow(),
            filters=filters or {},
            recorded_requests=[]
        )
        db.add(recording)
        db.commit()
        db.refresh(recording)
        
        # 初始化录制会话
        self.recording_sessions[scenario_id] = {
            "recording_id": recording.id,
            "requests": [],
            "start_time": time.time(),
            "filters": filters or {}
        }
        
        # 通知前端录制开始
        self._broadcast_event({
            "type": "recording_started",
            "scenario_id": scenario_id,
            "recording_id": recording.id,
            "name": name
        })
        
        return recording
    
    def stop_recording(self, db: Session, scenario_id: int) -> Optional[ScenarioRecording]:
        """停止录制"""
        if scenario_id not in self.recording_sessions:
            return None
        
        session = self.recording_sessions[scenario_id]
        recording_id = session["recording_id"]
        
        # 更新录制记录
        recording = db.query(ScenarioRecording).filter(
            ScenarioRecording.id == recording_id
        ).first()
        
        if recording:
            recording.status = "completed"
            recording.completed_at = datetime.utcnow()
            recording.recorded_requests = session["requests"]
            recording.total_requests = len(session["requests"])
            
            # 保存请求到scenario_requests表
            for request_data in session["requests"]:
                scenario_request = ScenarioRequest(
                    recording_id=recording_id,
                    sequence=request_data["sequence"],
                    method=request_data["method"],
                    url=request_data["url"],
                    headers=request_data["headers"],
                    body=request_data.get("body"),
                    original_status_code=request_data.get("response_status"),
                    original_headers=request_data.get("response_headers"),
                    original_body=request_data.get("response_body"),
                    original_response_time=request_data.get("response_time"),
                    created_at=datetime.fromtimestamp(request_data["timestamp"])
                )
                db.add(scenario_request)
            
            db.commit()
            db.refresh(recording)
        
        # 清理录制会话
        del self.recording_sessions[scenario_id]
        
        # 通知前端录制完成
        self._broadcast_event({
            "type": "recording_completed",
            "scenario_id": scenario_id,
            "recording_id": recording_id,
            "total_requests": len(session["requests"])
        })
        
        return recording
    
    def record_request(self, scenario_id: int, request_data: Dict) -> bool:
        """录制请求"""
        if scenario_id not in self.recording_sessions:
            return False
        
        session = self.recording_sessions[scenario_id]
        filters = session["filters"]
        
        # 应用过滤器
        if not self._should_record_request(request_data, filters):
            return False
        
        # 添加到录制列表，使用flow.id作为请求ID以便后续匹配响应
        request_record = {
            "id": request_data.get("id"),  # 使用flow.id而不是生成新UUID
            "method": request_data.get("method"),
            "url": request_data.get("url"),
            "headers": request_data.get("headers", {}),
            "body": request_data.get("request_body"),
            "response_status": request_data.get("response_status"),
            "response_headers": request_data.get("response_headers", {}),
            "response_body": request_data.get("response_body"),
            "response_time": request_data.get("response_time"),
            "timestamp": request_data.get("timestamp", time.time()),
            "sequence": len(session["requests"]) + 1
        }
        
        session["requests"].append(request_record)
        
        # 实时通知前端
        self._broadcast_event({
            "type": "request_recorded",
            "scenario_id": scenario_id,
            "recording_id": session["recording_id"],
            "request": request_record,
            "total_count": len(session["requests"])
        })
        
        return True
    
    def update_request_response(self, scenario_id: int, request_id: str, response_data: Dict) -> bool:
        """更新录制中的请求响应数据"""
        if scenario_id not in self.recording_sessions:
            return False
        
        session = self.recording_sessions[scenario_id]
        
        # 查找对应的请求记录并更新响应数据
        for request_record in session["requests"]:
            if str(request_record.get('id')) == str(request_id):
                request_record.update({
                    "response_status": response_data.get("response_status"),
                    "response_headers": response_data.get("response_headers", {}),
                    "response_body": response_data.get("response_body"),
                    "response_time": response_data.get("response_time")
                })
                
                # 实时通知前端响应更新
                self._broadcast_event({
                    "type": "request_response_updated",
                    "scenario_id": scenario_id,
                    "recording_id": session["recording_id"],
                    "request_id": request_id,
                    "response_data": response_data
                })
                
                return True
        
        return False
    
    def _should_record_request(self, request_data: Dict, filters: Dict) -> bool:
        """判断是否应该录制该请求"""
        # 域名过滤
        if "domains" in filters and filters["domains"]:
            domain = request_data.get("domain", "")
            if not any(d in domain for d in filters["domains"]):
                return False
        
        # 方法过滤
        if "methods" in filters and filters["methods"]:
            method = request_data.get("method", "")
            if method not in filters["methods"]:
                return False
        
        # URL路径过滤
        if "url_patterns" in filters and filters["url_patterns"]:
            url = request_data.get("url", "")
            if not any(pattern in url for pattern in filters["url_patterns"]):
                return False
        
        return True
    
    # ==================== 回放管理 ====================
    
    async def start_execution(self, db: Session, scenario_id: int, recording_id: int, 
                            name: str, header_replacements: Dict = None) -> Optional[ScenarioExecution]:
        """开始执行回放"""
        scenario = self.get_scenario(db, scenario_id)
        recording = db.query(ScenarioRecording).filter(
            ScenarioRecording.id == recording_id,
            ScenarioRecording.scenario_id == scenario_id
        ).first()
        
        if not scenario or not recording:
            return None

        if recording.status != "completed":
            raise ValueError("录制未完成，无法执行")
        
        # 检查是否已有活跃执行
        if scenario_id in self.execution_sessions:
            raise ValueError("该场景已有活跃的执行会话")

        # 从数据库获取录制的请求，先校验再创建执行记录，避免空录制留下 running 脏数据。
        scenario_requests = db.query(ScenarioRequest).filter(
            ScenarioRequest.recording_id == recording_id
        ).order_by(ScenarioRequest.sequence).all()
        if not scenario_requests:
            raise ValueError("录制中没有可执行的请求")
        
        # 创建执行记录
        execution = ScenarioExecution(
            scenario_id=scenario_id,
            recording_id=recording_id,
            name=name,
            status="running",
            started_at=datetime.utcnow()
        )
        db.add(execution)
        db.commit()
        db.refresh(execution)
        
        # 合并请求头替换配置
        final_header_replacements = {}
        if scenario.replay_config and "header_replacements" in scenario.replay_config:
            final_header_replacements.update(scenario.replay_config["header_replacements"])
        if header_replacements:
            final_header_replacements.update(header_replacements)
        
        # 转换为执行格式
        requests_data = []
        for req in scenario_requests:
            requests_data.append({
                "id": str(req.id),  # 使用数据库ID
                "sequence": req.sequence,
                "method": req.method,
                "url": req.url,
                "headers": req.headers,
                "body": req.body,
                "response_status": req.original_status_code,
                "response_headers": req.original_headers,
                "response_body": req.original_body,
                "response_time": req.original_response_time
            })
        
        # 初始化执行会话
        self.execution_sessions[scenario_id] = {
            "execution_id": execution.id,
            "recording_id": recording_id,
            "requests": requests_data,
            "current_index": 0,
            "results": [],
            "start_time": time.time(),
            "header_replacements": final_header_replacements,
            "scenario": scenario
        }
        
        # 通知前端执行开始
        await self.websocket_manager.broadcast({
            "type": "execution_started",
            "scenario_id": scenario_id,
            "execution_id": execution.id,
            "name": name,
            "total_requests": len(requests_data)
        })
        
        print(f"[场景测试] 创建执行任务: scenario_id={scenario_id}, execution_id={execution.id}, requests={len(requests_data)}")
        
        # 异步执行回放 - 不传递db参数，在任务内部创建新的会话
        task = asyncio.create_task(self._execute_requests(scenario_id))
        print(f"[场景测试] 异步任务已创建: {task}")
        
        return execution
    
    async def _execute_requests(self, scenario_id: int):
        """执行请求回放"""
        print(f"[场景测试] _execute_requests 开始执行: scenario_id={scenario_id}")
        
        if scenario_id not in self.execution_sessions:
            print(f"[场景测试] 错误: 执行会话不存在: {scenario_id}")
            return
        
        # 使用新的数据库会话以避免连接问题
        db_session = SessionLocal()
        print(f"[场景测试] 创建新的数据库会话")
        
        try:
            session = self.execution_sessions[scenario_id]
            requests = session["requests"]
            results = []
            
            print(f"[场景测试] 开始执行场景 {scenario_id}，共 {len(requests)} 个请求")
            print(f"[场景测试] 执行会话信息: execution_id={session['execution_id']}, recording_id={session['recording_id']}")
            
            # 配置HTTP客户端，禁用SSL验证以避免证书问题
            print(f"[场景测试] 创建 HTTP 客户端")
            # 增加超时时间到60秒，避免长时间请求超时
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(60.0, connect=10.0),  # 总超时60秒，连接超时10秒
                verify=False,  # 禁用SSL证书验证
                follow_redirects=False,  # 保留原始状态码，避免 302 被隐藏
                trust_env=False  # 不读取系统/环境代理，避免回放被本机代理状态影响
            ) as client:
                print(f"[场景测试] HTTP 客户端已创建，开始执行请求")
                for i, request_data in enumerate(requests):
                    print(f"[场景测试] 执行请求 {i+1}/{len(requests)}: {request_data['method']} {request_data['url']}")
                    try:
                        # 准备请求头，应用替换规则
                        original_headers = request_data.get("headers") or {}
                        header_replacements = session.get("header_replacements", {})
                        headers = self._headers_for_replay(
                            self._apply_header_replacements(original_headers, header_replacements)
                        )
                        
                        # 调试日志：显示请求头替换情况
                        if header_replacements:
                            print(f"应用请求头替换规则: {header_replacements}")
                            for key, value in header_replacements.items():
                                if key in original_headers:
                                    print(f"替换请求头 {key}: {original_headers[key]} -> {value}")
                                else:
                                    print(f"添加新请求头 {key}: {value}")
                            print(f"最终请求头: {headers}")
                        else:
                            print("没有请求头替换规则")
                        
                        # 发送请求
                        start_time = time.time()
                        response = await client.request(
                            method=request_data["method"],
                            url=request_data["url"],
                            headers=headers,
                            content=request_data.get("body")
                        )
                        response_time = int((time.time() - start_time) * 1000)
                        
                        # 对比结果
                        replay_data = {
                            "status_code": response.status_code,
                            "headers": dict(response.headers),
                            "body": response.text,
                            "response_time": response_time
                        }
                        
                        comparison = self._compare_responses(request_data, replay_data)
                        
                        result = {
                            "request_id": request_data["id"],
                            "sequence": i + 1,
                            "original": {
                                "status_code": request_data.get("response_status"),
                                "response_time": request_data.get("response_time")
                            },
                            "replay": replay_data,
                            "comparison": comparison,
                            "success": comparison["is_match"]
                        }
                        
                        results.append(result)
                        session["current_index"] = i + 1
                        
                        print(f"[场景测试] 请求执行成功: {request_data['method']} {request_data['url']} -> {response.status_code}")
                        
                        # 实时通知进度
                        try:
                            await self.websocket_manager.broadcast({
                                "type": "execution_progress",
                                "scenario_id": scenario_id,
                                "execution_id": session["execution_id"],
                                "current": i + 1,
                                "total": len(requests),
                                "result": result
                            })
                            print(f"[场景测试] 已发送进度通知: {i+1}/{len(requests)}")
                        except Exception as ws_error:
                            print(f"[场景测试] WebSocket 通知失败: {ws_error}")
                        
                        # 小延迟让前端有时间处理进度更新（可选）
                        # await asyncio.sleep(0.05)  # 可以完全注释掉以获得最快速度
                        
                    except Exception as e:
                        print(f"[场景测试] 请求执行失败: {e}")
                        print(f"[场景测试] 请求详情: {request_data['method']} {request_data['url']}")
                        import traceback
                        print(f"[场景测试] 错误堆栈:\n{traceback.format_exc()}")
                        
                        # 创建失败的回放数据结构
                        failed_replay_data = {
                            "status_code": None,
                            "headers": None,
                            "body": None,
                            "response_time": None
                        }
                        
                        # 尝试进行对比（即使回放失败）
                        try:
                            comparison = self._compare_responses(request_data, failed_replay_data)
                        except Exception as comp_error:
                            print(f"[场景测试] 对比失败: {comp_error}")
                            comparison = {"is_match": False, "differences": []}
                        
                        result = {
                            "request_id": request_data["id"],
                            "sequence": i + 1,
                            "original": {
                                "status_code": request_data.get("response_status"),
                                "response_time": request_data.get("response_time")
                            },
                            "replay": failed_replay_data,  # 确保包含replay字段
                            "comparison": comparison,
                            "error": str(e),
                            "success": False
                        }
                        results.append(result)
                        session["current_index"] = i + 1
                        
                        # 实时通知进度（即使出错也要通知）
                        try:
                            await self.websocket_manager.broadcast({
                                "type": "execution_progress",
                                "scenario_id": scenario_id,
                                "execution_id": session["execution_id"],
                                "current": i + 1,
                                "total": len(requests),
                                "result": result
                            })
                            print(f"[场景测试] 已发送进度通知: {i+1}/{len(requests)}")
                        except Exception as ws_error:
                            print(f"[场景测试] WebSocket 通知失败: {ws_error}")
                        
                        # 继续执行下一个请求，不要因为一个失败就停止
                        continue
            
            # 完成执行
            print(f"[场景测试] 所有请求执行完成，共 {len(results)} 个结果，开始保存")
            await self._complete_execution(db_session, scenario_id, results)
            print(f"[场景测试] 执行结果已保存")
            
        except Exception as e:
            print(f"[场景测试] 执行回放失败: {e}")
            import traceback
            traceback.print_exc()
            
            # 标记执行失败
            if scenario_id in self.execution_sessions:
                session = self.execution_sessions[scenario_id]
                execution_id = session["execution_id"]
                print(f"[场景测试] 标记执行失败: execution_id={execution_id}")
                
                execution = db_session.query(ScenarioExecution).filter(
                    ScenarioExecution.id == execution_id
                ).first()
                
                if execution:
                    execution.status = "failed"
                    execution.completed_at = datetime.utcnow()
                    db_session.commit()
                    print(f"[场景测试] 执行状态已更新为失败")
                
                del self.execution_sessions[scenario_id]
        
        finally:
            print(f"[场景测试] 关闭数据库会话")
            db_session.close()
    
    async def _complete_execution(self, db: Session, scenario_id: int, results: List[Dict]):
        """完成执行"""
        print(f"[场景测试] _complete_execution 开始: scenario_id={scenario_id}, results={len(results)}")
        
        if scenario_id not in self.execution_sessions:
            print(f"[场景测试] 执行会话不存在，无法完成: {scenario_id}")
            return
        
        session = self.execution_sessions[scenario_id]
        execution_id = session["execution_id"]
        
        print(f"[场景测试] 计算统计信息: execution_id={execution_id}")
        
        # 计算统计信息
        total_requests = len(results)
        success_requests = sum(1 for r in results if r.get("success", False))
        failed_requests = total_requests - success_requests
        
        response_times = [r.get("replay", {}).get("response_time", 0) 
                         for r in results if "replay" in r and r.get("replay", {}).get("response_time")]
        avg_response_time = int(sum(response_times) / len(response_times)) if response_times else 0
        max_response_time = max(response_times) if response_times else 0
        min_response_time = min(response_times) if response_times else 0
        
        print(f"[场景测试] 统计: total={total_requests}, success={success_requests}, failed={failed_requests}")
        
        # 更新执行记录
        print(f"[场景测试] 更新执行记录到数据库")
        execution = db.query(ScenarioExecution).filter(
            ScenarioExecution.id == execution_id
        ).first()
        
        if execution:
            execution.status = "completed"
            execution.completed_at = datetime.utcnow()
            execution.total_requests = total_requests
            execution.success_requests = success_requests
            execution.failed_requests = failed_requests
            execution.execution_results = results
            execution.avg_response_time = avg_response_time
            execution.max_response_time = max_response_time
            execution.min_response_time = min_response_time
            
            # 保存每个请求的执行结果到数据库
            print(f"[场景测试] 开始保存 {len(results)} 个请求结果到数据库")
            saved_count = 0
            for result in results:
                try:
                    request_id = result["request_id"]
                    
                    # 查找对应的请求记录（request_id是数据库ID的字符串形式）
                    request_record = db.query(ScenarioRequest).filter(
                        ScenarioRequest.id == int(request_id)
                    ).first()
                    
                    if request_record:
                        # 更新执行结果
                        request_record.execution_id = execution_id
                        request_record.replay_status_code = result.get("replay", {}).get("status_code")
                        request_record.replay_headers = result.get("replay", {}).get("headers")
                        request_record.replay_body = result.get("replay", {}).get("body")
                        request_record.replay_response_time = result.get("replay", {}).get("response_time")
                        request_record.is_match = result.get("success", False)
                        request_record.diff_details = result.get("comparison", {}).get("differences", [])
                        saved_count += 1
                        
                except Exception as e:
                    print(f"[场景测试] 保存请求执行结果失败: {e}")
                    continue
            
            print(f"[场景测试] 已保存 {saved_count}/{len(results)} 个请求结果")
            db.commit()
            print(f"[场景测试] 数据库提交成功")
        
        # 清理执行会话
        print(f"[场景测试] 清理执行会话")
        del self.execution_sessions[scenario_id]
        
        # 通知前端执行完成
        print(f"[场景测试] 发送执行完成通知")
        try:
            await self.websocket_manager.broadcast({
                "type": "execution_completed",
                "scenario_id": scenario_id,
                "execution_id": execution_id,
                "summary": {
                    "total_requests": total_requests,
                    "success_requests": success_requests,
                    "failed_requests": failed_requests,
                    "avg_response_time": avg_response_time
                }
            })
            print(f"[场景测试] 执行完成通知已发送")
        except Exception as ws_error:
            print(f"[场景测试] WebSocket 通知失败: {ws_error}")
    
    def _compare_responses(self, original: Dict, replay: Dict) -> Dict:
        """对比响应结果"""
        comparison = {
            "is_match": True,
            "differences": []
        }
        
        # 状态码对比
        orig_status = original.get("response_status")
        replay_status = replay.get("status_code")
        if orig_status != replay_status:
            comparison["is_match"] = False
            comparison["differences"].append({
                "field": "status_code",
                "original": orig_status,
                "replay": replay_status
            })
        
        # 响应体对比（简化版）
        orig_body = original.get("response_body", "") or ""
        replay_body = replay.get("body", "") or ""
        if orig_body != replay_body:
            # 计算相似度
            similarity = difflib.SequenceMatcher(None, orig_body, replay_body).ratio()
            if similarity < 0.95:  # 95%相似度阈值
                comparison["is_match"] = False
                
                # 限制返回内容的大小，避免过大的数据
                max_length = 10000  # 最多返回10KB
                orig_body_truncated = orig_body[:max_length] if len(orig_body) > max_length else orig_body
                replay_body_truncated = replay_body[:max_length] if len(replay_body) > max_length else replay_body
                
                comparison["differences"].append({
                    "field": "response_body",
                    "similarity": similarity,
                    "original": orig_body_truncated,
                    "replay": replay_body_truncated,
                    "original_length": len(orig_body),
                    "replay_length": len(replay_body),
                    "truncated": len(orig_body) > max_length or len(replay_body) > max_length
                })
        
        return comparison
    
    def _apply_header_replacements(self, original_headers: Dict, replacements: Dict) -> Dict:
        """应用请求头替换规则"""
        headers = original_headers.copy()
        
        for header_name, new_value in replacements.items():
            # 支持大小写不敏感的匹配
            header_name_lower = header_name.lower()
            
            # 查找匹配的请求头（大小写不敏感）
            matching_key = None
            for key in headers.keys():
                if key.lower() == header_name_lower:
                    matching_key = key
                    break
            
            if matching_key:
                # 替换现有请求头
                headers[matching_key] = new_value
            else:
                # 添加新请求头
                headers[header_name] = new_value
        
        return headers

    @staticmethod
    def _execution_request_detail_from_result(request_record: ScenarioRequest, result: Optional[Dict] = None) -> Dict:
        """Build one execution-detail row without depending on mutable ScenarioRequest replay columns."""
        result = result or {}
        original_result = result.get("original") if isinstance(result.get("original"), dict) else {}
        replay_result = result.get("replay") if isinstance(result.get("replay"), dict) else None
        comparison_result = result.get("comparison") if isinstance(result.get("comparison"), dict) else None

        original_status = original_result.get("status_code")
        original_time = original_result.get("response_time")
        original = {
            "status_code": request_record.original_status_code if original_status is None else original_status,
            "headers": request_record.original_headers,
            "body": request_record.original_body,
            "response_time": request_record.original_response_time if original_time is None else original_time,
        }

        if replay_result is not None:
            replay = {
                "status_code": replay_result.get("status_code"),
                "headers": replay_result.get("headers"),
                "body": replay_result.get("body"),
                "response_time": replay_result.get("response_time"),
            }
        else:
            replay = {
                "status_code": request_record.replay_status_code,
                "headers": request_record.replay_headers,
                "body": request_record.replay_body,
                "response_time": request_record.replay_response_time,
            }

        if comparison_result is not None:
            comparison = dict(comparison_result)
            if "diff_details" not in comparison:
                comparison["diff_details"] = comparison.get("differences", [])
            if "is_match" not in comparison:
                comparison["is_match"] = bool(result.get("success", False))
        else:
            comparison = {
                "is_match": request_record.is_match,
                "diff_details": request_record.diff_details,
            }

        success = result.get("success") if "success" in result else comparison.get("is_match")

        return {
            "id": request_record.id,
            "sequence": result.get("sequence") or request_record.sequence,
            "method": request_record.method,
            "url": request_record.url,
            "headers": request_record.headers,
            "body": request_record.body,
            "original": original,
            "replay": replay,
            "comparison": comparison,
            "success": bool(success),
            "error": result.get("error"),
            "created_at": request_record.created_at.isoformat() + 'Z' if request_record.created_at else None,
        }

    def _build_execution_request_details(
        self,
        requests: List[ScenarioRequest],
        execution_results: Optional[Any] = None,
    ) -> List[Dict]:
        request_by_id = {str(request.id): request for request in requests}
        used_request_ids = set()
        details: List[Dict] = []

        if isinstance(execution_results, list) and execution_results:
            sorted_results = sorted(
                [result for result in execution_results if isinstance(result, dict)],
                key=lambda result: result.get("sequence") or 0,
            )
            for result in sorted_results:
                request_record = request_by_id.get(str(result.get("request_id")))
                if not request_record:
                    continue
                used_request_ids.add(str(request_record.id))
                details.append(self._execution_request_detail_from_result(request_record, result))

        for request_record in requests:
            if str(request_record.id) not in used_request_ids:
                details.append(self._execution_request_detail_from_result(request_record))

        return sorted(details, key=lambda item: item.get("sequence") or 0)
    
    # ==================== 查询方法 ====================
    
    def get_recordings(self, db: Session, scenario_id: int) -> List[ScenarioRecording]:
        """获取场景的录制列表"""
        return db.query(ScenarioRecording).filter(
            ScenarioRecording.scenario_id == scenario_id
        ).order_by(desc(ScenarioRecording.created_at)).all()
    
    def get_executions(self, db: Session, scenario_id: int) -> List[ScenarioExecution]:
        """获取场景的执行列表"""
        return db.query(ScenarioExecution).filter(
            ScenarioExecution.scenario_id == scenario_id
        ).order_by(desc(ScenarioExecution.created_at)).all()
    
    def get_recording_status(self, scenario_id: int) -> Optional[Dict]:
        """获取录制状态"""
        if scenario_id in self.recording_sessions:
            session = self.recording_sessions[scenario_id]
            return {
                "is_recording": True,
                "recording_id": session["recording_id"],
                "request_count": len(session["requests"]),
                "duration": int(time.time() - session["start_time"])
            }
        return {"is_recording": False}
    
    def get_execution_status(self, scenario_id: int) -> Optional[Dict]:
        """获取执行状态"""
        if scenario_id in self.execution_sessions:
            session = self.execution_sessions[scenario_id]
            return {
                "is_executing": True,
                "execution_id": session["execution_id"],
                "current_index": session["current_index"],
                "total_requests": len(session["requests"]),
                "duration": int(time.time() - session["start_time"])
            }
        return {"is_executing": False}
    
    def get_recording_detail(self, db: Session, recording_id: int) -> Optional[Dict]:
        """获取录制详情"""
        try:
            # 获取录制基本信息
            recording = db.query(ScenarioRecording).filter(
                ScenarioRecording.id == recording_id
            ).first()
            
            if not recording:
                return None
            
            # 获取录制的请求列表
            requests = db.query(ScenarioRequest).filter(
                ScenarioRequest.recording_id == recording_id
            ).order_by(ScenarioRequest.sequence).all()
            
            # 构建请求详情列表
            request_details = []
            for req in requests:
                request_details.append({
                    "id": req.id,
                    "sequence": req.sequence,
                    "method": req.method,
                    "url": req.url,
                    "headers": req.headers,
                    "body": req.body,
                    "original_status_code": req.original_status_code,
                    "original_headers": req.original_headers,
                    "original_body": req.original_body,
                    "original_response_time": req.original_response_time,
                    "created_at": req.created_at.isoformat() + 'Z' if req.created_at else None
                })
            
            # 计算统计信息
            total_requests = len(request_details)
            avg_response_time = 0
            if total_requests > 0:
                response_times = [req["original_response_time"] for req in request_details if req["original_response_time"]]
                if response_times:
                    avg_response_time = sum(response_times) / len(response_times)
            
            return {
                "recording": {
                    "id": recording.id,
                    "scenario_id": recording.scenario_id,
                    "name": recording.name,
                    "description": recording.description,
                    "status": recording.status,
                    "started_at": recording.started_at.isoformat() + 'Z' if recording.started_at else None,
                    "completed_at": recording.completed_at.isoformat() + 'Z' if recording.completed_at else None,
                    "total_requests": recording.total_requests,
                    "filters": recording.filters,
                    "created_at": recording.created_at.isoformat() + 'Z' if recording.created_at else None
                },
                "requests": request_details,
                "statistics": {
                    "total_requests": total_requests,
                    "avg_response_time": round(avg_response_time, 2) if avg_response_time else 0,
                    "status_codes": self._get_status_code_distribution([req["original_status_code"] for req in request_details]),
                    "methods": self._get_method_distribution([req["method"] for req in request_details])
                }
            }
        except Exception as e:
            print(f"获取录制详情失败: {e}")
            return None

    def delete_recording(self, db: Session, recording_id: int) -> bool:
        """删除录制"""
        try:
            recording = db.query(ScenarioRecording).filter(
                ScenarioRecording.id == recording_id
            ).first()
            
            if not recording:
                return False
            
            # 检查录制是否正在进行
            if recording.status == "recording" or recording.scenario_id in self.recording_sessions:
                raise ValueError("无法删除正在进行的录制")

            execution_count = db.query(ScenarioExecution).filter(
                ScenarioExecution.recording_id == recording_id
            ).count()
            if execution_count:
                raise ValueError("该录制已有执行历史，请先删除执行记录")
            
            # 删除相关的请求记录
            db.query(ScenarioRequest).filter(
                ScenarioRequest.recording_id == recording_id
            ).delete()
            
            # 删除录制记录
            db.delete(recording)
            db.commit()
            
            return True
        except ValueError:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            print(f"删除录制失败: {e}")
            return False
    
    def get_execution_detail(self, db: Session, execution_id: int) -> Optional[Dict]:
        """获取执行详情"""
        try:
            # 获取执行基本信息
            execution = db.query(ScenarioExecution).filter(
                ScenarioExecution.id == execution_id
            ).first()
            
            if not execution:
                return None
            
            # 获取执行的请求结果 - 查找所有相关的请求
            # 首先通过execution_id查找，如果没有结果，则通过recording_id查找
            requests = db.query(ScenarioRequest).filter(
                ScenarioRequest.execution_id == execution_id
            ).order_by(ScenarioRequest.sequence).all()
            
            # 如果通过execution_id没找到请求，尝试通过recording_id查找
            if not requests:
                requests = db.query(ScenarioRequest).filter(
                    ScenarioRequest.recording_id == execution.recording_id
                ).order_by(ScenarioRequest.sequence).all()
            
            # 构建请求详情列表。优先使用 execution_results 快照，避免同一录制多次执行时
            # ScenarioRequest 上的最新 replay 字段覆盖旧执行详情。
            request_details = self._build_execution_request_details(
                requests,
                execution.execution_results,
            )
            success_count = sum(1 for req in request_details if req.get("success"))
            failed_count = len(request_details) - success_count
            
            # 计算统计信息
            total_requests = len(request_details)
            success_rate = (success_count / total_requests * 100) if total_requests > 0 else 0
            
            # 计算响应时间统计
            replay_times = [req["replay"]["response_time"] for req in request_details if req["replay"]["response_time"]]
            avg_response_time = sum(replay_times) / len(replay_times) if replay_times else 0
            max_response_time = max(replay_times) if replay_times else 0
            min_response_time = min(replay_times) if replay_times else 0
            
            return {
                "execution": {
                    "id": execution.id,
                    "scenario_id": execution.scenario_id,
                    "recording_id": execution.recording_id,
                    "name": execution.name,
                    "status": execution.status,
                    "started_at": execution.started_at.isoformat() + 'Z' if execution.started_at else None,
                    "completed_at": execution.completed_at.isoformat() + 'Z' if execution.completed_at else None,
                    "total_requests": execution.total_requests,
                    "success_requests": execution.success_requests,
                    "failed_requests": execution.failed_requests,
                    "avg_response_time": execution.avg_response_time,
                    "max_response_time": execution.max_response_time,
                    "min_response_time": execution.min_response_time,
                    "created_at": execution.created_at.isoformat() + 'Z' if execution.created_at else None
                },
                "requests": request_details,
                "statistics": {
                    "total_requests": total_requests,
                    "success_requests": success_count,
                    "failed_requests": failed_count,
                    "success_rate": round(success_rate, 2),
                    "avg_response_time": round(avg_response_time, 2),
                    "max_response_time": max_response_time,
                    "min_response_time": min_response_time,
                    "status_codes": self._get_status_code_distribution([req["replay"]["status_code"] for req in request_details]),
                    "methods": self._get_method_distribution([req["method"] for req in request_details]),
                    "response_time_distribution": self._get_response_time_distribution(replay_times)
                }
            }
        except Exception as e:
            print(f"获取执行详情失败: {e}")
            return None

    def delete_execution(self, db: Session, execution_id: int) -> bool:
        """删除执行记录"""
        try:
            execution = db.query(ScenarioExecution).filter(
                ScenarioExecution.id == execution_id
            ).first()
            
            if not execution:
                return False
            
            # 检查执行是否正在进行
            if execution.status in {"running", "executing"} or execution.scenario_id in self.execution_sessions:
                raise ValueError("无法删除正在进行的执行")

            db.query(ScenarioRequest).filter(
                ScenarioRequest.execution_id == execution_id
            ).update(
                {
                    "execution_id": None,
                    "replay_status_code": None,
                    "replay_headers": None,
                    "replay_body": None,
                    "replay_response_time": None,
                    "is_match": None,
                    "diff_details": None,
                },
                synchronize_session=False,
            )
            
            # 删除执行记录
            db.delete(execution)
            db.commit()
            
            return True
        except ValueError:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            print(f"删除执行记录失败: {e}")
            return False
    
    def _get_status_code_distribution(self, status_codes: list) -> Dict:
        """获取状态码分布"""
        distribution = {}
        for code in status_codes:
            if code is not None:
                distribution[str(code)] = distribution.get(str(code), 0) + 1
        return distribution
    
    def _get_method_distribution(self, methods: list) -> Dict:
        """获取请求方法分布"""
        distribution = {}
        for method in methods:
            if method:
                distribution[method] = distribution.get(method, 0) + 1
        return distribution
    
    def _get_response_time_distribution(self, response_times: list) -> Dict:
        """获取响应时间分布"""
        if not response_times:
            return {}
        
        # 按响应时间范围分组
        ranges = {
            "0-100ms": 0,
            "100-500ms": 0,
            "500ms-1s": 0,
            "1s-3s": 0,
            "3s+": 0
        }
        
        for time_ms in response_times:
            if time_ms <= 100:
                ranges["0-100ms"] += 1
            elif time_ms <= 500:
                ranges["100-500ms"] += 1
            elif time_ms <= 1000:
                ranges["500ms-1s"] += 1
            elif time_ms <= 3000:
                ranges["1s-3s"] += 1
            else:
                ranges["3s+"] += 1
        
        return ranges

# 全局实例
scenario_service = ScenarioService()
