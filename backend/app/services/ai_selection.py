"""Request-scoped model selection; never mutate a saved SQLAlchemy provider."""
from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace
from typing import Optional

from pydantic import BaseModel, Field, ValidationError
from fastapi import HTTPException, Request


class AISelection(BaseModel):
    model: Optional[str] = Field(default=None, max_length=160, pattern=r"^[A-Za-z0-9][A-Za-z0-9_./:@+\-]*$")
    reasoning_effort: Optional[str] = Field(default=None, max_length=40, pattern=r"^[a-zA-Z0-9_-]*$")
    runtime_id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[a-f0-9]*$")


_selection: ContextVar[dict] = ContextVar('netproxy_ai_selection', default={})


@contextmanager
def use_ai_selection(selection: AISelection):
    token = _selection.set(selection.model_dump(include={'model', 'reasoning_effort', 'runtime_id'}, exclude_none=True))
    try:
        yield
    finally:
        _selection.reset(token)


async def selection_dependency(request: Request):
    value = {}
    if request.method == 'POST' and await request.body():
        try:
            value = await request.json()
        except ValueError:
            raise HTTPException(422, '请求 JSON 格式错误') from None
    try:
        selection = AISelection.model_validate(value)
    except ValidationError:
        raise HTTPException(422, '模型、运行时或推理强度格式不正确') from None
    with use_ai_selection(selection):
        yield


def selected_provider(provider):
    overrides = _selection.get()
    fields = ('id', 'name', 'provider_type', 'base_url', 'api_key', 'model', 'enabled', 'is_default', 'temperature', 'timeout_seconds', 'runtime_id', 'reasoning_effort')
    result = SimpleNamespace(**{key: getattr(provider, key, None) for key in fields})
    for key, value in overrides.items():
        setattr(result, key, value or None)
    result.explicit_model = 'model' in overrides
    if result.provider_type != 'codex' and (result.runtime_id or result.reasoning_effort):
        raise HTTPException(422, '当前接入不支持 Codex 运行时或推理强度参数')
    return result
