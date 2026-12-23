from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base
from app.models.database import Base
from datetime import datetime

class Scenario(Base):
    """测试场景模型"""
    __tablename__ = "scenarios"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, comment="场景名称")
    description = Column(Text, comment="场景描述")
    created_by = Column(Integer, comment="创建者ID")
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")
    is_active = Column(Boolean, default=True, comment="是否启用")
    
    # 录制配置
    recording_config = Column(JSON, comment="录制配置")
    
    # 回放配置
    replay_config = Column(JSON, comment="回放配置，包含请求头替换等")
    
    # 关联关系
    recordings = relationship("ScenarioRecording", back_populates="scenario", cascade="all, delete-orphan")
    executions = relationship("ScenarioExecution", back_populates="scenario", cascade="all, delete-orphan")
    
class ScenarioRecording(Base):
    """场景录制记录"""
    __tablename__ = "scenario_recordings"
    
    id = Column(Integer, primary_key=True, index=True)
    scenario_id = Column(Integer, ForeignKey("scenarios.id"), nullable=False)
    name = Column(String(255), nullable=False, comment="录制名称")
    description = Column(Text, comment="录制描述")
    
    # 录制状态
    status = Column(String(50), default="pending", comment="录制状态: pending, recording, completed, failed")
    started_at = Column(DateTime, comment="开始录制时间")
    completed_at = Column(DateTime, comment="完成录制时间")
    
    # 录制数据
    recorded_requests = Column(JSON, comment="录制的请求数据")
    total_requests = Column(Integer, default=0, comment="总请求数")
    
    # 录制配置
    filters = Column(JSON, comment="录制过滤器")
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关联关系
    scenario = relationship("Scenario", back_populates="recordings")
    executions = relationship("ScenarioExecution", back_populates="recording")

class ScenarioExecution(Base):
    """场景执行记录"""
    __tablename__ = "scenario_executions"
    
    id = Column(Integer, primary_key=True, index=True)
    scenario_id = Column(Integer, ForeignKey("scenarios.id"), nullable=False)
    recording_id = Column(Integer, ForeignKey("scenario_recordings.id"), nullable=False)
    name = Column(String(255), nullable=False, comment="执行名称")
    
    # 执行状态
    status = Column(String(50), default="pending", comment="执行状态: pending, running, completed, failed")
    started_at = Column(DateTime, comment="开始执行时间")
    completed_at = Column(DateTime, comment="完成执行时间")
    
    # 执行结果
    total_requests = Column(Integer, default=0, comment="总请求数")
    success_requests = Column(Integer, default=0, comment="成功请求数")
    failed_requests = Column(Integer, default=0, comment="失败请求数")
    
    # 执行数据
    execution_results = Column(JSON, comment="执行结果详情")
    comparison_results = Column(JSON, comment="对比结果")
    
    # 性能指标
    avg_response_time = Column(Integer, comment="平均响应时间(ms)")
    max_response_time = Column(Integer, comment="最大响应时间(ms)")
    min_response_time = Column(Integer, comment="最小响应时间(ms)")
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关联关系
    scenario = relationship("Scenario", back_populates="executions")
    recording = relationship("ScenarioRecording", back_populates="executions")

class ScenarioRequest(Base):
    """场景请求详情"""
    __tablename__ = "scenario_requests"
    
    id = Column(Integer, primary_key=True, index=True)
    recording_id = Column(Integer, ForeignKey("scenario_recordings.id"), nullable=False)
    execution_id = Column(Integer, ForeignKey("scenario_executions.id"), nullable=True)
    
    # 请求信息
    method = Column(String(10), nullable=False)
    url = Column(Text, nullable=False)
    headers = Column(JSON, comment="请求头")
    body = Column(Text, comment="请求体")
    
    # 原始响应（录制时）
    original_status_code = Column(Integer, comment="原始状态码")
    original_headers = Column(JSON, comment="原始响应头")
    original_body = Column(Text, comment="原始响应体")
    original_response_time = Column(Integer, comment="原始响应时间(ms)")
    
    # 回放响应（执行时）
    replay_status_code = Column(Integer, comment="回放状态码")
    replay_headers = Column(JSON, comment="回放响应头")
    replay_body = Column(Text, comment="回放响应体")
    replay_response_time = Column(Integer, comment="回放响应时间(ms)")
    
    # 对比结果
    is_match = Column(Boolean, comment="响应是否匹配")
    diff_details = Column(JSON, comment="差异详情")
    
    # 执行顺序
    sequence = Column(Integer, nullable=False, comment="执行顺序")
    
    created_at = Column(DateTime, default=datetime.utcnow)
