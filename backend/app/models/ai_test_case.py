from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text

from app.models.database import Base


class AITestCase(Base):
    """AI 生成并可执行的接口测试用例。"""

    __tablename__ = "ai_test_cases"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    source_type = Column(String(40), default="traffic", nullable=False)
    source_id = Column(String(120), nullable=True)
    method = Column(String(10), default="GET", nullable=False)
    url = Column(Text, nullable=False)
    headers = Column(JSON, nullable=True)
    request_body = Column(Text, nullable=True)
    assertions = Column(JSON, nullable=True)
    expected = Column(JSON, nullable=True)
    priority = Column(String(20), default="P1", nullable=False)
    category = Column(String(80), default="regression", nullable=False)
    status = Column(String(40), default="draft", nullable=False)
    provider = Column(JSON, nullable=True)
    raw_case = Column(JSON, nullable=True)
    last_run_status = Column(String(40), nullable=True)
    last_run_summary = Column(Text, nullable=True)
    last_run_result = Column(JSON, nullable=True)
    last_run_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
