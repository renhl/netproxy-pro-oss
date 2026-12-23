from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime, JSON, Index, LargeBinary, inspect, text
from sqlalchemy.dialects.mysql import LONGBLOB
from sqlalchemy.orm import deferred
from sqlalchemy.sql import func
from .database import Base


REQUEST_EXTRA_FIELDS = {
    "source",
    "replayed_from",
    "replay_original_url",
    "replay_error",
    "request_body_kind",
    "request_content_type",
    "request_body_size",
    "request_body_truncated",
    "request_body_available",
    "response_body_kind",
    "response_content_type",
    "response_body_size",
    "response_body_truncated",
    "response_body_available",
    "response_image_preview_skipped",
    "response_image_preview_reason",
    "resolved_ip",
    "remote_ip",
    "server_ip",
    "client_ip",
    "client_address",
    "client_addr",
    "remote_address",
    "server_address",
    "upstream_address",
    "source_address",
    "host",
    "authority",
    "server_name",
    "protocol",
    "scheme",
    "tls_established",
    "tls_version",
    "cipher_suite",
    "alpn",
    "sni",
    "request_start_timestamp",
    "request_end_timestamp",
    "response_start_timestamp",
    "response_end_timestamp",
    "server_start_timestamp",
    "server_tcp_setup_timestamp",
    "server_tls_setup_timestamp",
    "dns_start_timestamp",
    "dns_end_timestamp",
    "dns_ms",
    "connect_ms",
    "tls_ms",
    "request_ms",
    "wait_ms",
    "response_ms",
    "timings",
}


class Request(Base):
    """
    请求记录模型
    用于存储通过代理的所有HTTP请求和响应数据
    """
    __tablename__ = "np_requests"
    
    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True, comment="请求ID")
    
    # 项目关联
    project_id = Column(BigInteger, nullable=False, index=True, comment="项目ID")
    
    # 请求基本信息
    method = Column(String(10), nullable=False, comment="请求方法")
    url = Column(Text, nullable=False, comment="完整 URL")
    domain = Column(String(255), nullable=False, index=True, comment="域名")
    path = Column(String(500), nullable=False, comment="请求路径")
    
    # 请求数据
    headers = Column(JSON, comment="请求头")
    request_body = Column(Text, comment="请求体")
    request_body_binary = deferred(Column(LargeBinary().with_variant(LONGBLOB(), "mysql")))
    
    # 响应数据
    response_status = Column(Integer, comment="响应状态码")
    response_headers = Column(JSON, comment="响应头")
    response_body = Column(Text, comment="响应体")
    response_body_binary = deferred(Column(LargeBinary().with_variant(LONGBLOB(), "mysql")))
    response_time = Column(Integer, comment="响应时间(毫秒)")
    
    # 状态信息
    status = Column(String(20), default="pending", comment="请求状态: pending, completed, error")
    extra = Column(JSON, comment="扩展调试元数据，如来源、二进制/图片体积和重发失败原因")
    
    # 时间戳
    created_at = Column(DateTime, default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), comment="更新时间")
    

_created_at_index = Index("ix_np_requests_created_at", Request.created_at)


def ensure_request_schema(bind) -> None:
    """Idempotently add columns and indexes missing from existing installs."""
    inspector = inspect(bind)
    if not inspector.has_table(Request.__tablename__):
        return

    existing_columns = {column["name"] for column in inspector.get_columns(Request.__tablename__)}
    with bind.begin() as connection:
        if "extra" not in existing_columns:
            ddl = (
                "ALTER TABLE np_requests ADD COLUMN extra JSON NULL COMMENT "
                "'扩展调试元数据，如来源、二进制/图片体积和重发失败原因'"
                if bind.dialect.name == "mysql"
                else "ALTER TABLE np_requests ADD COLUMN extra JSON"
            )
            connection.execute(text(ddl))
        binary_type = "LONGBLOB" if bind.dialect.name == "mysql" else "BLOB"
        for name in ("request_body_binary", "response_body_binary"):
            if name not in existing_columns:
                connection.execute(text(f"ALTER TABLE np_requests ADD COLUMN {name} {binary_type}"))

    _created_at_index.create(bind=bind, checkfirst=True)
