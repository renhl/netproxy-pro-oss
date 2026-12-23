from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text

from app.models.database import Base


class AIProviderConfig(Base):
    """本机 AI Provider 配置。

    API Key 只在本机数据库中保存，所有接口响应都会脱敏返回。
    """

    __tablename__ = "ai_provider_configs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    provider_type = Column(String(40), nullable=False, default="openai")
    base_url = Column(String(500), nullable=False)
    api_key = Column(Text, nullable=True)
    model = Column(String(160), nullable=False)
    runtime_id = Column(String(64), nullable=True)
    reasoning_effort = Column(String(40), nullable=True)
    enabled = Column(Boolean, default=True, nullable=False)
    is_default = Column(Boolean, default=False, nullable=False)
    temperature = Column(Float, default=0.2, nullable=False)
    timeout_seconds = Column(Integer, default=45, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


def ensure_ai_provider_schema(engine):
    """Add nullable preferences without touching existing accounts or defaults."""
    from sqlalchemy import inspect, text
    columns = {column['name'] for column in inspect(engine).get_columns('ai_provider_configs')}
    with engine.begin() as connection:
        for name, size in [('runtime_id', 64), ('reasoning_effort', 40)]:
            if name not in columns:
                connection.execute(text(f'ALTER TABLE ai_provider_configs ADD COLUMN {name} VARCHAR({size}) NULL'))
