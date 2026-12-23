"""Data-only analysis recipes. A recipe never grants unattended execution rights."""
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictPlanModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class ResourcePin(StrictPlanModel):
    id: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_-]+$')
    revision: int = Field(gt=0, strict=True)


class ToolPin(ResourcePin):
    tools: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode='after')
    def tool_names(self):
        if any(not name or len(name) > 160 or any(ord(c) < 32 for c in name) for name in self.tools) or len(set(self.tools)) != len(self.tools):
            raise ValueError('工具白名单名称必须唯一且不超过 160 字符')
        return self


class PlanModelChoice(StrictPlanModel):
    provider_id: int = Field(default=0, ge=0, strict=True)
    model: str = Field(default='', max_length=160)
    runtime_id: str = Field(default='', max_length=64)
    reasoning_effort: str = Field(default='', max_length=40)

    @model_validator(mode='after')
    def no_hidden_choice(self):
        if self.provider_id == 0 and any((self.model, self.runtime_id, self.reasoning_effort)):
            raise ValueError('未绑定接入时不能隐藏保存模型参数')
        return self


class AnalysisPlan(StrictPlanModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default='', max_length=1000)
    enabled: bool = Field(default=False, strict=True)
    skill: ResourcePin | None = None
    model_choice: PlanModelChoice = Field(default_factory=PlanModelChoice)
    mcps: list[ToolPin] = Field(default_factory=list, max_length=8)

    @model_validator(mode='after')
    def unique_services(self):
        if len({pin.id for pin in self.mcps}) != len(self.mcps):
            raise ValueError('同一方案不能重复绑定 MCP 服务')
        return self


def plan_payload(value):
    try:
        payload = AnalysisPlan.model_validate(value).model_dump()
        from app.services.ai_extension_store import check_text
        import json
        check_text(json.dumps(payload, ensure_ascii=False))
        return payload
    except ValueError:
        # Pydantic's raw error may contain rejected credentials or captured data.
        raise ValueError('方案格式不正确：仅保存名称、说明、模型选择与固定版本的技能/MCP 白名单，不保存正文、凭据或工具参数') from None


def check_plan_dependencies(plan, get_resource):
    dependencies = []
    for pin, kind in ([(plan['skill'], 'skill')] if plan['skill'] else []) + [(pin, 'mcp') for pin in plan['mcps']]:
        row = get_resource(pin['id'])
        if row['kind'] != kind or not row['enabled'] or row['revision'] != pin['revision']:
            raise ValueError('方案依赖已更新、停用或删除，请重新绑定版本；不会自动换技能或扩大工具范围')
        dependencies.append(row)
    return dependencies


def require_plan_tool(plan, resource_id, revision, tool=None):
    pin = next((item for item in plan['mcps'] if item['id'] == resource_id and item['revision'] == revision), None)
    if not pin or (tool is not None and tool not in pin['tools']):
        raise ValueError('该服务或工具不在当前方案白名单中；请先修改方案并重新审核')
