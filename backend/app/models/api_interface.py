from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class ApiInterface(Base):
    """
    API接口模型
    用于存储和管理API接口信息
    """
    __tablename__ = "np_api_interfaces"
    
    # 主键
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="接口ID")
    
    # 项目关联
    project_id = Column(BigInteger, ForeignKey("np_projects.id", ondelete="CASCADE"), nullable=False, index=True, comment="项目ID")
    
    # 接口基本信息
    name = Column(String(200), nullable=False, comment="接口名称")
    description = Column(Text, comment="接口描述")
    method = Column(String(10), nullable=False, comment="请求方法")
    url = Column(String(1000), nullable=False, comment="接口URL")
    path = Column(String(500), nullable=False, comment="接口路径")
    
    # 请求信息
    request_headers = Column(JSON, comment="请求头")
    request_params = Column(JSON, comment="请求参数")
    request_body = Column(Text, comment="请求体")
    request_body_type = Column(String(20), default="json", comment="请求体类型: json, form, raw")
    
    # 响应信息
    response_status = Column(Integer, comment="响应状态码")
    response_headers = Column(JSON, comment="响应头")
    response_body = Column(Text, comment="响应体")
    response_time = Column(Integer, comment="响应时间(毫秒)")
    
    # 分类和标签
    category = Column(String(100), comment="接口分类")
    tags = Column(JSON, comment="标签列表")
    
    # 状态信息
    status = Column(Integer, default=1, comment="状态：1-启用，0-禁用")
    is_mock_enabled = Column(Integer, default=0, comment="是否启用Mock：1-启用，0-禁用")
    
    # 时间戳
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 关联关系
    project = relationship("Project", back_populates="api_interfaces")

class ApiCollection(Base):
    """
    API集合模型
    用于组织和管理多个API接口
    """
    __tablename__ = "np_api_collections"
    
    # 主键
    id = Column(BigInteger, primary_key=True, autoincrement=True, comment="集合ID")
    
    # 项目关联
    project_id = Column(BigInteger, ForeignKey("np_projects.id", ondelete="CASCADE"), nullable=False, index=True, comment="项目ID")
    
    # 集合基本信息
    name = Column(String(200), nullable=False, comment="集合名称")
    description = Column(Text, comment="集合描述")
    version = Column(String(50), comment="版本号")
    
    # 导入信息
    import_source = Column(String(100), comment="导入来源: markdown, swagger, postman, manual")
    import_file = Column(String(500), comment="导入文件路径")
    import_data = Column(JSON, comment="导入的原始数据")
    
    # 状态信息
    status = Column(Integer, default=1, comment="状态：1-启用，0-禁用")
    
    # 时间戳
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 关联关系
    project = relationship("Project", back_populates="api_collections")
    
    # 创建索引以优化查询性能


