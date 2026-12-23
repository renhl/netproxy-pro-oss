from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime, JSON, Index
from sqlalchemy.sql import func
from .database import Base

class MockRule(Base):
    """
    重新设计的 Mock 规则模型
    支持完整的请求头、请求参数、响应头、响应参数 Mock
    """
    __tablename__ = "np_mock_rules_new"
    
    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True, comment="规则ID")
    
    # 项目关联
    project_id = Column(Integer, nullable=False, default=1, index=True, comment="项目ID")
    
    # 规则基本信息
    name = Column(String(200), nullable=False, comment="规则名称")
    description = Column(Text, comment="规则描述")
    
    # 匹配条件
    method = Column(String(10), nullable=False, comment="请求方法")
    url_pattern = Column(String(1000), nullable=False, comment="URL 匹配模式")
    
    # 请求 Mock 配置
    mock_request_headers = Column(JSON, comment="Mock 请求头")
    mock_request_params = Column(JSON, comment="Mock 请求参数")
    mock_request_body = Column(Text, comment="Mock 请求体")
    
    # 响应 Mock 配置
    mock_response_status = Column(Integer, default=200, comment="Mock 响应状态码")
    mock_response_headers = Column(JSON, comment="Mock 响应头")
    mock_response_params = Column(JSON, comment="Mock 响应参数/字段")
    mock_response_body = Column(Text, comment="Mock 响应体（完整 JSON 字符串）")
    
    # 原始请求信息（从监控保存时使用）
    original_request_headers = Column(JSON, comment="原始请求头")
    original_request_body = Column(Text, comment="原始请求体")
    original_response_headers = Column(JSON, comment="原始响应头")
    original_response_body = Column(Text, comment="原始响应体")
    
    # 高级配置
    delay_ms = Column(Integer, default=0, comment="延迟时间(毫秒)")
    priority = Column(Integer, default=0, comment="优先级，数字越大优先级越高")
    
    # 规则来源
    source = Column(String(20), default='manual', comment="规则来源: manual/monitor/curl/ai")
    
    # 状态管理
    is_enabled = Column(Integer, default=1, comment="是否启用：1-启用，0-禁用")
    
    # Mock 类型控制
    mock_type = Column(String(20), default='response', comment="Mock 类型: request-仅修改请求, response-仅返回响应, both-请求响应都修改")
    
    # 统计信息
    hit_count = Column(Integer, default=0, comment="命中次数")
    last_hit_at = Column(DateTime, comment="最后命中时间")
    
    # 时间戳
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 创建索引以优化查询性能
    __table_args__ = (
        Index('idx_mock_project_method', 'project_id', 'method'),
        Index('idx_mock_enabled_priority', 'is_enabled', 'priority'),
        Index('idx_mock_url_pattern', 'url_pattern'),
        Index('idx_mock_source', 'source'),
    )
