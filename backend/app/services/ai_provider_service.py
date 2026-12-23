import ipaddress
import json
import os
import re
import tomllib
from copy import copy, deepcopy
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.models.ai_provider import AIProviderConfig
from app.models.database import SessionLocal
from app.services.ai_completion_client import ai_completion_client
from app.services.ai_context_service import ai_context_service


SENSITIVE_HEADER_NAMES = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "api-key",
    "x-auth-token",
    "x-access-token",
    "token",
}


PROVIDER_PRESETS = {
    "codex": {
        "label": "本机 Codex",
        "base_url": "local://codex",
        "model": "default",
        "support_level": "local_client",
        "capabilities": {"chat": True, "json": True, "tools": False},
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4.1-mini",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": True},
    },
    "openai": {
        "label": "OpenAI 原生",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4.1-mini",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": True},
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": False},
    },
    "siliconflow": {
        "label": "硅基流动",
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "deepseek-ai/DeepSeek-V3",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": False},
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": True},
    },
    "bailian": {
        "label": "阿里云百炼 / DashScope",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": True},
    },
    "aliyun": {
        "label": "阿里云百炼 / DashScope",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": True},
    },
    "moonshot": {
        "label": "Moonshot AI",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": False},
    },
    "minimax": {
        "label": "MiniMax",
        "base_url": "https://api.minimaxi.com/v1",
        "model": "MiniMax-Text-01",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": False},
    },
    "zhipu": {
        "label": "智谱 AI",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "support_level": "verified",
        "capabilities": {"chat": True, "json": True, "tools": True},
    },
    "ollama": {
        "label": "Ollama / 本地模型",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "llama3.1",
        "support_level": "local",
        "capabilities": {"chat": True, "json": False, "tools": False},
    },
    "custom": {
        "label": "自定义 OpenAI-compatible",
        "base_url": "",
        "model": "",
        "support_level": "custom",
        "capabilities": {"chat": True, "json": True, "tools": False},
    },
}


class AIProviderService:
    """统一 AI Provider、结构化分析和本地兜底逻辑。"""

    def provider_presets(self) -> Dict[str, Dict[str, Any]]:
        return PROVIDER_PRESETS

    def local_codex_defaults(self) -> Optional[Dict[str, Any]]:
        """读取本机 Codex 的非敏感 Provider 默认值，不读取或返回登录凭据。"""
        runtime_status = ai_completion_client.codex_runtime_status()
        if not runtime_status["installed"]:
            return None

        codex_home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex").expanduser()
        config_path = codex_home / "config.toml"
        model = PROVIDER_PRESETS["codex"]["model"]
        try:
            if config_path.is_file():
                with config_path.open("rb") as config_file:
                    config = tomllib.load(config_file)
                model = str(config.get("model") or model).strip()
        except (OSError, tomllib.TOMLDecodeError, TypeError):
            pass
        return {
            "name": "本机 Codex",
            "provider_type": "codex",
            "base_url": "local://codex",
            "model": model,
            "ready": runtime_status["ready"],
            "status_message": runtime_status["message"],
        }

    def ensure_local_codex_provider(self, db: Session) -> Optional[AIProviderConfig]:
        existing = db.query(AIProviderConfig).filter(AIProviderConfig.provider_type == "codex").first()
        if existing:
            return existing

        defaults = self.local_codex_defaults()
        if not defaults or not defaults["ready"]:
            return None

        if db.query(AIProviderConfig).count() > 0:
            return None

        provider = AIProviderConfig(
            name=defaults["name"],
            provider_type=defaults["provider_type"],
            base_url=defaults["base_url"],
            model=defaults["model"],
            api_key=None,
            enabled=True,
            is_default=True,
            temperature=0.2,
            timeout_seconds=120,
        )
        db.add(provider)
        db.commit()
        db.refresh(provider)
        return provider

    def serialize_provider(self, provider: AIProviderConfig) -> Dict[str, Any]:
        return {
            "runtime_id": provider.runtime_id,
            "reasoning_effort": provider.reasoning_effort,
            "id": provider.id,
            "name": provider.name,
            "provider_type": provider.provider_type,
            "base_url": provider.base_url,
            "model": provider.model,
            "enabled": provider.enabled,
            "is_default": provider.is_default,
            "temperature": provider.temperature,
            "timeout_seconds": provider.timeout_seconds,
            "has_api_key": bool(provider.api_key),
            "api_key_masked": self._mask_api_key(provider.api_key),
            "diagnostics": self.provider_diagnostics(provider),
            "created_at": provider.created_at.isoformat() + "Z" if provider.created_at else None,
            "updated_at": provider.updated_at.isoformat() + "Z" if provider.updated_at else None,
        }

    def list_providers(self, db: Session) -> List[AIProviderConfig]:
        self.ensure_local_codex_provider(db)
        return db.query(AIProviderConfig).order_by(AIProviderConfig.is_default.desc(), AIProviderConfig.id.asc()).all()

    def get_provider(self, db: Session, provider_id: Optional[int] = None) -> Optional[AIProviderConfig]:
        if provider_id == 0:
            return None  # Explicit local-only mode, never fall back to the default account.
        if provider_id:
            return db.query(AIProviderConfig).filter(AIProviderConfig.id == provider_id).first()
        provider = (
            db.query(AIProviderConfig)
            .filter(AIProviderConfig.enabled.is_(True), AIProviderConfig.is_default.is_(True))
            .first()
        )
        if provider:
            return provider
        return db.query(AIProviderConfig).filter(AIProviderConfig.enabled.is_(True)).order_by(AIProviderConfig.id.asc()).first()

    def get_provider_chain(self, db: Session, provider_id: Optional[int] = None) -> List[AIProviderConfig]:
        """返回 AI 调用候选链；0 表示本地规则，指定正数时只尝试该 provider。"""
        if provider_id == 0:
            return []
        self.ensure_local_codex_provider(db)
        if provider_id:
            provider = self.get_provider(db, provider_id)
            return [provider] if provider else []
        return (
            db.query(AIProviderConfig)
            .filter(AIProviderConfig.enabled.is_(True))
            .order_by(AIProviderConfig.is_default.desc(), AIProviderConfig.id.asc())
            .all()
        )

    def create_provider(self, db: Session, data: Dict[str, Any]) -> AIProviderConfig:
        data = self._apply_provider_defaults(data)
        provider_count = db.query(AIProviderConfig).count()
        is_default = bool(data.get("is_default")) or provider_count == 0
        if is_default:
            self._clear_default(db)

        provider = AIProviderConfig(
            name=data["name"],
            provider_type=data["provider_type"],
            base_url=data["base_url"],
            api_key=None if data["provider_type"] == "codex" else data.get("api_key") or None,
            model=data["model"],
            runtime_id=data.get('runtime_id') or None if data['provider_type'] == 'codex' else None,
            reasoning_effort=data.get('reasoning_effort') or None if data['provider_type'] == 'codex' else None,
            enabled=bool(data.get("enabled", True)),
            is_default=is_default,
            temperature=float(data.get("temperature", 0.2)),
            timeout_seconds=int(data.get("timeout_seconds", 45)),
        )
        db.add(provider)
        db.commit()
        db.refresh(provider)
        return provider

    def update_provider(self, db: Session, provider: AIProviderConfig, data: Dict[str, Any]) -> AIProviderConfig:
        merged = {
            "name": provider.name,
            "provider_type": data.get("provider_type", provider.provider_type),
            "base_url": data.get("base_url", provider.base_url),
            "model": data.get("model", provider.model),
            "enabled": data.get("enabled", provider.enabled),
            "temperature": data.get("temperature", provider.temperature),
            "timeout_seconds": data.get("timeout_seconds", provider.timeout_seconds),
        }
        merged = self._apply_provider_defaults(merged)

        provider.name = merged["name"]
        provider.provider_type = merged["provider_type"]
        provider.base_url = merged["base_url"]
        provider.model = merged["model"]
        provider.runtime_id = (data.get('runtime_id', provider.runtime_id) or None) if provider.provider_type == 'codex' else None
        provider.reasoning_effort = (data.get('reasoning_effort', provider.reasoning_effort) or None) if provider.provider_type == 'codex' else None
        provider.enabled = bool(merged.get("enabled", True))
        provider.temperature = float(merged.get("temperature", 0.2))
        provider.timeout_seconds = int(merged.get("timeout_seconds", 45))
        provider.updated_at = datetime.utcnow()

        if provider.provider_type == "codex":
            provider.api_key = None
        elif "api_key" in data:
            provider.api_key = data.get("api_key") or None

        if data.get("is_default") is True:
            self._clear_default(db)
            provider.is_default = True
        elif data.get("is_default") is False:
            provider.is_default = False

        if not provider.enabled and provider.is_default:
            provider.is_default = False

        db.commit()
        self._ensure_one_default(db)
        db.refresh(provider)
        return provider

    def delete_provider(self, db: Session, provider: AIProviderConfig) -> None:
        db.delete(provider)
        db.commit()
        self._ensure_one_default(db)

    async def test_provider(self, db: Session, provider_id: int) -> Dict[str, Any]:
        provider = self.get_provider(db, provider_id)
        if not provider:
            return {"success": False, "message": "AI Provider 不存在"}
        if provider.provider_type not in {"codex", "ollama", "custom"} and not provider.api_key:
            return {"success": False, "message": "请先填写 API Key 后再测试连接"}
        from app.services.ai_selection import selected_provider
        provider = selected_provider(provider)

        result = await ai_completion_client.complete_json(
            provider,
            [
                {"role": "system", "content": "Return compact JSON only. Do a real workflow probe, not only ping."},
                {
                    "role": "user",
                    "content": (
                        "请按 NetProxy Pro 的真实接口分析任务返回 JSON object，字段包括 "
                        "ok、message、summary、severity、likely_causes、cases。"
                        "样本：POST /api/order/create 返回 HTTP 200，响应体 {\"code\":30003,\"msg\":\"调用支付中心签约错误\"}。"
                        "只输出 JSON，不要输出 Markdown。"
                    ),
                },
            ],
            fallback={"ok": False},
            max_tokens=900,
        )
        if result["source"] == "ai" and result.get("data", {}).get("ok") is True:
            return {
                "success": True,
                "message": "AI Provider 真实工作流探针通过",
                "data": result["data"],
                "diagnostics": self.provider_diagnostics(provider),
            }
        if result["source"] == "ai":
            return {
                "success": False,
                "message": "AI Provider 已响应，但真实工作流探针未通过",
                "error_type": "invalid_probe_result",
                "data": result.get("data") or {},
                "diagnostics": self.provider_diagnostics(provider),
            }
        return {
            "success": False,
            "message": result.get("provider_error") or "AI Provider 测试失败",
            "error_type": result.get("provider_error_type") or "unknown",
            "data": result["data"],
            "diagnostics": self.provider_diagnostics(provider),
        }

    async def generate_test_cases(
        self,
        db: Session,
        request_data: Dict[str, Any],
        provider_id: Optional[int] = None,
        objective: str = "",
    ) -> Dict[str, Any]:
        normalized = self.normalize_request(request_data)
        fallback = self.local_test_cases(normalized)
        messages = [
            self._system_message(),
            {
                "role": "user",
                "content": (
                    "基于下面抓到的 HTTP 请求和响应，生成接口测试用例。"
                    "必须输出 JSON object，字段包括 summary、cases、risks、recommendations。"
                    "cases 中每项包含 id、name、priority、category、method、url、request、assertions、expected、notes。\n"
                    f"目标补充：{objective or '覆盖成功、异常、边界、鉴权和幂等场景'}\n"
                    f"抓包数据：{json.dumps(normalized, ensure_ascii=False)}"
                ),
            },
        ]
        return await self.complete_json(db, messages, fallback, provider_id, max_tokens=2600)

    async def analyze_request_error(
        self,
        db: Session,
        request_data: Dict[str, Any],
        provider_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        normalized = self.normalize_request(request_data)
        fallback = self.local_error_analysis(normalized)
        messages = [
            self._system_message(),
            {
                "role": "user",
                "content": (
                    "分析这个接口请求/响应的错误原因。必须输出 JSON object，字段包括 "
                    "summary、severity、likely_causes、request_fixes、backend_checks、evidence、recommendations。"
                    "不要泄露或复述敏感头原文。\n"
                    f"抓包数据：{json.dumps(normalized, ensure_ascii=False)}"
                ),
            },
        ]
        return await self.complete_json(db, messages, fallback, provider_id, max_tokens=1400)

    async def analyze_traffic(
        self,
        db: Session,
        requests: List[Dict[str, Any]],
        provider_id: Optional[int] = None,
        scope: str = "live",
    ) -> Dict[str, Any]:
        normalized = [self.normalize_request(item) for item in requests[-80:]]
        compact_requests = [self._compact_request(item) for item in normalized]
        context = ai_context_service.build_traffic_context(normalized, scope)
        fallback = self.local_traffic_analysis(normalized, scope)
        messages = [
            self._system_message(),
            {
                "role": "user",
                "content": (
                    "对这一组抓包流量做 QA/性能/错误分析，并给出可执行结论。必须输出 JSON object，字段包括 "
                    "summary、health_score、error_clusters、slow_requests、suspicious_patterns、recommendations、generated_cases。"
                    "请关注接口报错原因、重复失败、慢接口、可转成测试用例的关键请求。\n"
                    f"分析范围：{scope}\n"
                    f"上下文摘要：{json.dumps(context, ensure_ascii=False)}\n"
                    f"流量索引：{json.dumps(compact_requests, ensure_ascii=False)}"
                ),
            },
        ]
        return await self.complete_json(db, messages, fallback, provider_id, max_tokens=2600)

    async def search_traffic(
        self,
        db: Session,
        query: str,
        requests: List[Dict[str, Any]],
        provider_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        normalized = [self.normalize_request(item) for item in requests[-300:]]
        fallback_plan = self.local_search_plan(query)
        context = ai_context_service.build_traffic_context(normalized, "semantic_search", max_chars=9000)
        messages = [
            self._system_message(),
            {
                "role": "user",
                "content": (
                    "把用户的自然语言流量检索需求转换成结构化筛选计划。必须输出 JSON object，字段包括 "
                    "generated_filter、method、status_codes、status_ranges、domain_keywords、path_keywords、"
                    "content_type_keywords、min_duration_ms、body_keywords、include_errors、explanation。"
                    "只描述筛选条件，不要自行编造请求 ID。\n"
                    f"用户查询：{query}\n"
                    f"流量上下文：{json.dumps(context, ensure_ascii=False)}"
                ),
            },
        ]
        plan_result = await self.complete_json(db, messages, fallback_plan, provider_id, max_tokens=1200)
        plan = plan_result.get("data") if isinstance(plan_result.get("data"), dict) else fallback_plan
        matches = self.apply_search_plan(normalized, query, plan)
        plan["matched_ids"] = [item["id"] for item in matches]
        plan["matches"] = matches[:80]
        plan["match_count"] = len(matches)
        plan["summary"] = f"自然语言筛选命中 {len(matches)} 条请求。"
        plan.setdefault("generated_filter", fallback_plan.get("generated_filter", query))
        return {"success": True, "data": plan}

    async def analyze_scenario(
        self,
        db: Session,
        scenario_payload: Dict[str, Any],
        provider_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        requests = scenario_payload.get("requests") or []
        normalized_requests = [self.normalize_request(item) for item in requests[-80:]]
        payload = {**scenario_payload, "requests": normalized_requests}
        compact_payload = {**scenario_payload, "requests": [self._compact_request(item) for item in normalized_requests]}
        fallback = self.local_scenario_analysis(payload)
        messages = [
            self._system_message(),
            {
                "role": "user",
                "content": (
                    "分析这个场景录制/回放数据。必须输出 JSON object，字段包括 "
                    "summary、scenario_health、flow_findings、regression_risks、test_cases、recommendations。"
                    "重点关注场景链路完整性、错误接口、慢接口、回放差异和可新增的断言。\n"
                    f"场景数据：{json.dumps(compact_payload, ensure_ascii=False)}"
                ),
            },
        ]
        return await self.complete_json(db, messages, fallback, provider_id, max_tokens=2600)

    async def generate_mock_rule(
        self,
        db: Session,
        requirement: str,
        request_data: Optional[Dict[str, Any]] = None,
        provider_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        normalized_request = self.normalize_request(request_data or {}) if request_data else None
        fallback = self.local_mock_rule(requirement, normalized_request)
        messages = [
            self._system_message(),
            {
                "role": "user",
                "content": (
                    "根据自然语言需求生成 NetProxy Pro Mock 规则草案。必须输出 JSON object，字段包括 "
                    "name、description、method、url_pattern、mock_response_status、mock_response_headers、"
                    "mock_response_body、delay_ms、mock_type、priority、explanation。"
                    "url_pattern 支持完整 URL、路径、* 通配符和 {id} 单段路径变量。"
                    "不要输出 Markdown。\n"
                    f"需求：{requirement}\n"
                    f"当前选中请求：{json.dumps(normalized_request, ensure_ascii=False) if normalized_request else '无'}"
                ),
            },
        ]
        return await self.complete_json(db, messages, fallback, provider_id, max_tokens=1600)

    async def route_command(
        self,
        db: Session,
        command: str,
        app_context: Dict[str, Any],
        provider_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        fallback = self.local_command(command, app_context)
        if fallback.get("source") == "local_guard":
            return {"success": True, "data": fallback}
        if fallback.get("intent") != "CHAT" and fallback.get("confidence", 0) >= 0.8:
            return {"success": True, "data": {**fallback, "source": "local_rule"}}
        messages = [
            self._system_message(),
            {
                "role": "user",
                "content": (
                    "你是 NetProxy Pro 的全局命令中心。把用户命令解析成可执行 intent。必须输出 JSON object，字段包括 "
                    "intent、params、confidence、explanation。"
                    "支持 intent: NAVIGATE, CREATE_MOCK, ANALYZE_TRAFFIC, ANALYZE_REQUEST, TOGGLE_PROXY, CLEAR_TRAFFIC, EXPORT_HAR, CHAT。"
                    "路径只能是 /monitor、/mock、/scenario-test、/ai-cases、/environments、/settings、/settings?section=proxy、/settings?section=ai、/settings?section=certificate。\n"
                    f"用户命令：{command}\n"
                    f"应用上下文：{json.dumps(app_context, ensure_ascii=False)}"
                ),
            },
        ]
        return await self.complete_json(db, messages, fallback, provider_id, max_tokens=900)

    async def generate_mock_json(self, prompt: str, fallback: Dict[str, Any], provider_id: Optional[int] = None) -> Dict[str, Any]:
        db = SessionLocal()
        try:
            result = await self.complete_json(
                db,
                [
                    self._system_message(),
                    {"role": "user", "content": f"{prompt}\n只输出 JSON object，不要输出 Markdown。"},
                ],
                fallback,
                provider_id,
                max_tokens=1600,
            )
            return result["data"] if isinstance(result.get("data"), dict) else fallback
        finally:
            db.close()

    async def complete_json(
        self,
        db: Session,
        messages: List[Dict[str, str]],
        fallback: Dict[str, Any],
        provider_id: Optional[int] = None,
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        providers = self.get_provider_chain(db, provider_id)
        if not providers:
            if provider_id == 0:
                return self._with_metadata(fallback, "local_rule", "local_only", None, None)
            return self._with_metadata(fallback, "local_fallback", "not_configured", None, "未配置 AI Provider")

        provider_errors: List[str] = []
        last_provider: Optional[AIProviderConfig] = None
        last_error_type = "unknown"
        from app.services.ai_selection import selected_provider
        for saved_provider in providers:
            provider = selected_provider(saved_provider)
            last_provider = provider
            if not provider.enabled:
                provider_errors.append(f"{provider.name}: 已禁用")
                last_error_type = "disabled"
                continue
            if provider.provider_type not in {"codex", "ollama", "custom"} and not provider.api_key:
                provider_errors.append(f"{provider.name}: 缺少 API Key")
                last_error_type = "missing_api_key"
                continue

            result = await self._call_provider_json(provider, messages, fallback, max_tokens=max_tokens)
            if result["source"] == "ai":
                data, repaired = self._repair_ai_result(result["data"], fallback)
                provider_status = "ok_repaired" if repaired else "ok"
                if result.get("provider_recovered_from"):
                    provider_status = f"{provider_status}_after_retry:{result['provider_recovered_from']}"
                return self._with_metadata(data, "ai", provider_status, provider, None)

            retry_provider = None if provider.explicit_model else self._retry_provider_with_recommended_model(provider, result)
            if retry_provider:
                retry_result = await self._call_provider_json(retry_provider, messages, fallback, max_tokens=max_tokens)
                if retry_result["source"] == "ai":
                    data, repaired = self._repair_ai_result(retry_result["data"], fallback)
                    provider_status = "ok_repaired_after_model_retry" if repaired else "ok_after_model_retry"
                    payload = self._with_metadata(
                        data,
                        "ai",
                        f"{provider_status}:{result.get('provider_error_type') or 'unknown'}",
                        retry_provider,
                        None,
                    )
                    payload["data"]["provider_model_retry"] = {
                        "from": provider.model,
                        "to": retry_provider.model,
                        "reason": "model_provider_mismatch",
                    }
                    payload["data"]["provider_diagnostics"] = self.provider_diagnostics(provider)
                    return payload
                provider_errors.append(
                    f"{provider.name}({retry_provider.model} retry): {retry_result.get('provider_error') or 'AI 调用失败'}"
                )

            last_error_type = result.get("provider_error_type") or "unknown"
            provider_errors.append(f"{provider.name}: {result.get('provider_error') or 'AI 调用失败'}")

        provider_error = "；".join(provider_errors) or "AI 调用失败，已使用本地兜底分析"
        return self._with_metadata(
            fallback,
            "local_fallback",
            "api_error",
            last_provider,
            provider_error,
            last_error_type,
        )

    async def _call_provider_json(
        self,
        provider: AIProviderConfig,
        messages: List[Dict[str, str]],
        fallback: Dict[str, Any],
        max_tokens: int = 2048,
    ) -> Dict[str, Any]:
        return await ai_completion_client.complete_json(provider, messages, fallback, max_tokens=max_tokens)

    def normalize_request(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        raw_headers = request_data.get("headers") or {}
        domain_hint = self._safe_text(request_data.get("domain")).strip()
        host_hint = domain_hint or self._header_value(raw_headers, "host")
        path_hint = self._safe_text(request_data.get("path")).strip()
        url = self._normalize_request_url(
            self._truncate(str(request_data.get("url") or ""), 1200),
            path_hint,
            host_hint,
        )
        parsed = urlparse(url)
        response_status = request_data.get("response_status") or request_data.get("status_code")
        response_time = request_data.get("response_time")
        try:
            response_time = int(response_time) if response_time is not None else None
        except (TypeError, ValueError):
            response_time = None

        response_kind = request_data.get("response_body_kind")
        response_body = "" if response_kind == "image" else request_data.get("response_body")
        return {
            "id": str(request_data.get("id") or ""),
            "method": str(request_data.get("method") or "GET").upper(),
            "url": url,
            "domain": domain_hint or parsed.netloc or host_hint,
            "path": path_hint or parsed.path or (url if url.startswith("/") else "/"),
            "query": parsed.query or self._safe_text(request_data.get("query")).strip(),
            "headers": self._sanitize_headers(raw_headers),
            "request_body": self._truncate(self._safe_text(request_data.get("request_body")), 6000),
            "response_status": response_status,
            "response_headers": self._sanitize_headers(request_data.get("response_headers") or {}),
            "response_body": self._truncate(self._safe_text(response_body), 6000),
            "response_body_kind": response_kind or "text",
            "response_content_type": request_data.get("response_content_type"),
            "response_time": response_time,
            "status": request_data.get("status") or self._status_from_code(response_status),
            "timestamp": request_data.get("timestamp"),
        }

    def local_test_cases(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        method = request_data.get("method", "GET")
        url = request_data.get("url") or request_data.get("path") or ""
        observed_status = self._coerce_optional_int(request_data.get("response_status"))
        success_status = observed_status if observed_status is not None and observed_status < 400 else 200
        body_hint = "响应体包含业务成功标识或关键字段"
        completion_assertion = (
            f"HTTP 状态码为 {success_status}"
            if observed_status is not None
            else "请求能完成并返回明确 HTTP 状态码"
        )
        completion_expected = (
            {"status_code": success_status, "headers": {"content-type": request_data.get("response_content_type") or "application/json"}, "body_contains": []}
            if observed_status is not None
            else {"body_contains": []}
        )
        cases = [
            {
                "id": "TC-001",
                "name": "成功路径回归" if observed_status is not None else "请求完成性回归",
                "priority": "P0",
                "category": "success" if observed_status is not None else "network",
                "method": method,
                "url": url,
                "request": {
                    "headers": request_data.get("headers", {}),
                    "body": request_data.get("request_body") or None,
                    "query": request_data.get("query") or None,
                },
                "assertions": [
                    completion_assertion,
                    body_hint,
                    "响应时间在业务约定阈值内",
                ],
                "expected": completion_expected,
                "notes": "基于当前抓包自动生成，建议补充核心业务字段断言。",
            },
            {
                "id": "TC-002",
                "name": "缺少或无效鉴权",
                "priority": "P0",
                "category": "auth",
                "method": method,
                "url": url,
                "request": {"headers": self._headers_without_auth(request_data.get("headers", {})), "body": request_data.get("request_body") or None},
                "assertions": ["返回 401/403 或业务未授权错误", "不会返回敏感数据"],
                "expected": {"status_code": [401, 403], "body_contains": ["unauthorized", "forbidden", "未授权", "无权限"]},
                "notes": "移除 Authorization、Cookie、Token 类头后验证鉴权链路。",
            },
            {
                "id": "TC-003",
                "name": "参数边界与格式校验",
                "priority": "P1",
                "category": "validation",
                "method": method,
                "url": url,
                "request": {"headers": request_data.get("headers", {}), "body": "将必填字段置空、超长或类型错误"},
                "assertions": ["返回 400/422 或业务参数错误", "错误信息可定位到具体字段"],
                "expected": {"status_code": [400, 422], "body_contains": ["参数", "invalid", "required"]},
                "notes": "建议按请求体字段逐项展开数据驱动用例。",
            },
            {
                "id": "TC-004",
                "name": "服务端错误兜底",
                "priority": "P1",
                "category": "resilience",
                "method": method,
                "url": url,
                "request": {"headers": request_data.get("headers", {}), "body": request_data.get("request_body") or None},
                "assertions": ["上游异常时返回可识别错误结构", "日志中有 trace/request id", "无堆栈或敏感信息泄露"],
                "expected": {"status_code": [500, 502, 503, 504], "body_contains": ["error", "message"]},
                "notes": "可结合 Mock 制造上游超时或异常响应。",
            },
        ]
        return {
            "summary": f"已基于 {method} {request_data.get('path') or url} 生成 4 类核心测试用例。",
            "cases": cases,
            "risks": self._request_risks(request_data),
            "recommendations": ["将 P0 用例纳入回归集", "对请求体字段做数据驱动扩展", "为响应关键字段补充精确断言"],
        }

    def local_error_analysis(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        status = request_data.get("response_status")
        status_code = self._coerce_optional_int(status)
        response_time = request_data.get("response_time") or 0
        business_error = self._extract_business_error(request_data.get("response_body"))
        causes: List[Dict[str, Any]] = []
        severity = "low"
        if business_error:
            severity = self._business_error_severity(request_data, business_error)
            title = self._business_error_title(request_data, business_error)
            evidence = self._business_error_evidence(business_error)
            causes.append(self._cause(title, evidence, self._business_error_suggestion(request_data, business_error), 0.86))
        elif status_code is None:
            severity = "medium"
            causes.append(self._cause("请求未完成或连接中断", "没有捕获到响应状态码", "检查客户端超时、DNS、TLS 握手和代理连接状态", 0.7))
        elif status_code >= 500:
            severity = "high"
            causes.append(self._cause("服务端或上游依赖异常", f"HTTP {status}", "检查服务端异常日志、上游返回、网关超时和 trace id", 0.78))
        elif status_code == 404:
            severity = "medium"
            causes.append(self._cause("路由或资源不存在", "返回 404", "确认路径、环境域名、资源 id 和路由发布状态", 0.76))
        elif status_code in {401, 403}:
            severity = "high"
            causes.append(self._cause("鉴权或权限校验失败", f"返回 {status}", "检查 Authorization/Cookie、Token 过期、账号权限和环境隔离", 0.82))
        elif status_code in {400, 422}:
            severity = "medium"
            causes.append(self._cause("请求参数不符合接口约束", f"返回 {status}", "对照接口定义检查必填字段、类型、枚举值和签名参数", 0.8))
        elif response_time > 3000:
            severity = "medium"
            causes.append(self._cause("接口响应偏慢", f"响应时间 {response_time}ms", "检查慢查询、上游等待、网络延迟和缓存命中", 0.68))

        if response_time > 3000 and (not causes or causes[0]["title"] != "接口响应偏慢"):
            causes.append(self._cause("接口响应偏慢", f"响应时间 {response_time}ms", "排查上游支付/订单链路等待、数据库慢查询、网络重试和缓存命中", 0.68))

        if not causes:
            causes.append(self._cause("当前抓包未呈现明确错误", "状态码和耗时未命中高风险规则", "补充响应体业务 code、服务端日志和场景上下文后复查", 0.45))

        return {
            "summary": causes[0]["title"],
            "severity": severity,
            "likely_causes": causes,
            "request_fixes": [
                "确认请求路径、环境域名和方法是否符合接口定义",
                "补齐或刷新鉴权信息，避免复用过期 Token",
                "对请求体做 JSON 格式和必填字段校验",
            ],
            "backend_checks": [
                "按请求时间和 URL 查询服务端 access/error log",
                "检查上游依赖、数据库慢查询和网关超时配置",
                "确认响应体中的业务 code 与 HTTP 状态码是否一致",
            ],
            "evidence": {
                "status": status,
                "response_time": response_time,
                "path": request_data.get("path"),
                "response_excerpt": self._truncate(request_data.get("response_body") or "", 800),
                **({"business_code": business_error.get("code"), "business_message": business_error.get("message"), "request_id": business_error.get("request_id")} if business_error else {}),
            },
            "recommendations": self._error_recommendations(request_data, business_error),
        }

    def local_traffic_analysis(self, requests: List[Dict[str, Any]], scope: str) -> Dict[str, Any]:
        total = len(requests)
        status_counter = Counter(str(req.get("response_status") or "pending") for req in requests)
        errors = [req for req in requests if self._is_error(req)]
        slow = sorted(
            [req for req in requests if (req.get("response_time") or 0) >= 1000],
            key=lambda item: item.get("response_time") or 0,
            reverse=True,
        )[:10]
        clusters = self._cluster_errors(errors)
        health_score = max(0, min(100, 100 - len(errors) * 8 - len(slow) * 3))
        return {
            "summary": f"{scope} 流量共 {total} 条，请求异常 {len(errors)} 条，慢请求 {len(slow)} 条。",
            "health_score": health_score,
            "status_distribution": dict(status_counter),
            "error_clusters": clusters,
            "slow_requests": [self._compact_request(req) for req in slow],
            "suspicious_patterns": self._traffic_patterns(requests, errors),
            "recommendations": self._traffic_recommendations(errors, slow),
            "generated_cases": self._traffic_generated_cases(requests),
        }

    def local_scenario_analysis(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        requests = payload.get("requests") or []
        traffic = self.local_traffic_analysis(requests, f"场景 {payload.get('scenario', {}).get('name', '')}".strip())
        return {
            "summary": f"场景包含 {len(requests)} 条请求，健康分 {traffic['health_score']}。",
            "scenario_health": traffic["health_score"],
            "flow_findings": traffic["error_clusters"] + traffic["slow_requests"][:3],
            "regression_risks": self._scenario_risks(payload, requests),
            "test_cases": traffic["generated_cases"],
            "recommendations": traffic["recommendations"] + ["为关键链路添加状态码、响应字段和耗时断言"],
        }

    def local_mock_rule(self, requirement: str, request_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        text = (requirement or "").strip()
        lower = text.lower()
        method = self._extract_method(text) or (request_data or {}).get("method") or self._infer_method(text)
        status = self._extract_status_code(text) or 200
        url_pattern = (
            self._extract_url_or_path(text)
            or (request_data or {}).get("url")
            or (request_data or {}).get("path")
            or self._infer_url_pattern(text)
        )
        delay_ms = self._extract_delay_ms(text)
        response_body = self._mock_body_for_requirement(text, status)
        if "超时" in text or "timeout" in lower:
            status = 504 if status == 200 else status
            response_body = {"error": "网关超时", "message": "上游服务响应超时"}
        if "拒绝" in text or "block" in lower or "拦截" in text:
            status = 403 if status == 200 else status
            response_body = {"error": "访问被拒绝", "message": "请求已被 Mock 规则拦截"}

        return {
            "name": f"AI Mock - {method} {url_pattern}",
            "description": text or "AI 生成的 Mock 规则",
            "method": method,
            "url_pattern": url_pattern,
            "mock_type": "response",
            "mock_response_status": status,
            "mock_response_headers": {"Content-Type": "application/json"},
            "mock_response_body": json.dumps(response_body, ensure_ascii=False, indent=2),
            "delay_ms": delay_ms,
            "priority": 100,
            "is_enabled": False,
            "source": "ai",
            "explanation": "未配置 AI 或调用失败时由本地规则解析生成，保存前可继续编辑。",
        }

    def local_command(self, command: str, app_context: Dict[str, Any]) -> Dict[str, Any]:
        text = (command or "").strip()
        lower = text.lower()
        def has(*tokens: str) -> bool:
            return any(token in lower if re.search(r"[\u3400-\u9fff]", token)
                       else re.search(r"(?<![a-z0-9_])" + re.escape(token) + r"(?![a-z0-9_])", lower)
                       for token in tokens)

        if not text or re.search(r"不要|别(?:再|去)?|取消|勿|\b(?:don't|do not|cancel|never)\b", lower):
            return {**self._command("CHAT", {"message": "未执行操作；如需导航，请使用快速访问。"}, 1.0, "未执行操作"), "source": "local_guard"}
        if has("mock", "规则") and has("创建", "生成", "新增", "模拟", "返回", "拦截", "create", "generate"):
            return self._command("CREATE_MOCK", {"requirement": text}, 0.95, "生成可编辑 Mock 草稿，保存前请检查")
        traffic = has("流量", "请求", "抓包", "traffic", "requests", "capture")
        if has("清空", "clear") and (traffic or lower in ("清空", "clear")):
            return self._command("CLEAR_TRAFFIC", {}, 0.95, "清空全部抓包历史，需要确认")
        if (has("导出", "export") and (traffic or has("har"))) or lower in ("导出", "export", "har"):
            return self._command("EXPORT_HAR", {}, 0.95, "导出当前筛选抓包为 HAR")
        if has("start proxy", "开始代理", "启动代理"):
            return self._command("TOGGLE_PROXY", {"action": "start"}, 0.95, "启动代理")
        if has("stop proxy", "停止代理", "关闭代理"):
            return self._command("TOGGLE_PROXY", {"action": "stop"}, 0.95, "停止代理")
        mentions_settings = has("settings", "config", "configure", "setup", "change", "modify", "配置", "设置", "修改", "调整", "变更")
        if has("certificate", "cert", "ca", "https", "trust", "证书", "信任", "抓https"):
            return self._command("NAVIGATE", {"path": "/settings?section=certificate"}, 0.95, "打开 HTTPS 证书设置")
        if mentions_settings and any(token in lower for token in ["ai", "openai", "provider", "model", "api key", "模型", "服务商", "密钥", "大模型"]):
            return self._command("NAVIGATE", {"path": "/settings?section=ai"}, 0.95, "打开 AI 能力设置")
        if (
            mentions_settings and any(token in lower for token in ["proxy", "port", "代理", "端口", "系统代理"])
        ) or any(token in lower for token in ["监听地址", "局域网设备", "移动设备抓包"]):
            return self._command("NAVIGATE", {"path": "/settings?section=proxy"}, 0.95, "打开代理与端口设置")
        if has("环境", "environment"):
            return self._command("NAVIGATE", {"path": "/environments"}, 0.95, "打开环境配置")
        if any(token in lower for token in ["settings", "配置", "设置"]):
            return self._command("NAVIGATE", {"path": "/settings"}, 0.95, "打开系统设置")
        if has("monitor", "traffic", "capture", "流量", "抓包", "监控"):
            if any(token in lower for token in ["分析", "analyze", "诊断"]):
                return self._command("ANALYZE_TRAFFIC", {"scope": "monitor_filtered"}, 0.86, "分析当前抓包流量")
            return self._command("NAVIGATE", {"path": "/monitor"}, 0.9, "打开实时监控")
        if any(token in lower for token in ["mock", "规则"]):
            if any(token in lower for token in ["创建", "生成", "模拟", "返回", "拦截", "create", "generate"]):
                return self._command("CREATE_MOCK", {"requirement": text}, 0.88, "根据描述生成 Mock 规则")
            return self._command("NAVIGATE", {"path": "/mock"}, 0.86, "打开 Mock 服务")
        if any(token in lower for token in ["场景", "scenario", "回放", "录制"]):
            return self._command("NAVIGATE", {"path": "/scenario-test"}, 0.86, "打开场景测试")
        if has("用例", "测试用例", "case", "cases"):
            return self._command("NAVIGATE", {"path": "/ai-cases"}, 0.86, "打开 AI 用例库")
        if any(token in lower for token in ["环境", "environment"]):
            return self._command("NAVIGATE", {"path": "/environments"}, 0.86, "打开环境配置")
        if any(token in lower for token in ["start proxy", "开始代理", "启动代理"]):
            return self._command("TOGGLE_PROXY", {"action": "start"}, 0.95, "启动代理")
        if any(token in lower for token in ["stop proxy", "停止代理", "关闭代理"]):
            return self._command("TOGGLE_PROXY", {"action": "stop"}, 0.95, "停止代理")
        # Do not reinterpret unrelated "clear" / "export" phrases as destructive traffic actions.
        return self._command(
            "CHAT",
            {"message": "我可以帮你打开页面、控制代理、分析抓包流量，或用自然语言生成 Mock 规则。"},
            0.55,
            "本地命令解析未识别明确动作",
        )

    def local_search_plan(self, query: str) -> Dict[str, Any]:
        text = (query or "").strip()
        lower = text.lower()
        status_codes = [int(code) for code in re.findall(r"\b([1-5]\d{2})\b", text)]
        status_ranges: List[str] = []
        if any(token in lower for token in ["4xx", "客户端错误", "参数错误", "鉴权失败", "未授权"]):
            status_ranges.append("4xx")
        if any(token in lower for token in ["5xx", "服务端错误", "服务器错误", "网关", "超时"]):
            status_ranges.append("5xx")
        method = self._extract_method(text)
        min_duration_ms = self._extract_min_duration_ms(text)
        content_type_keywords: List[str] = []
        content_aliases = {
            "图片": "image",
            "image": "image",
            "json": "json",
            "html": "html",
            "js": "javascript",
            "css": "css",
            "font": "font",
        }
        for token, value in content_aliases.items():
            if token in lower:
                content_type_keywords.append(value)

        domain_keywords = re.findall(r"([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)", text)
        path_keywords = re.findall(r"(/[A-Za-z0-9_./*{}?=&:-]+)", text)
        body_keywords = []
        for marker in ["包含", "含有", "body", "响应"]:
            if marker in lower:
                body_keywords.extend([part for part in re.split(r"[\s，,。]+", text) if len(part) >= 2 and not part.startswith("/")])
                break

        generated_parts = []
        if method:
            generated_parts.append(f"method:{method}")
        generated_parts.extend(f"status:{code}" for code in status_codes)
        generated_parts.extend(f"status:{item}" for item in status_ranges)
        generated_parts.extend(f"domain:{item}" for item in domain_keywords)
        generated_parts.extend(f"path:{item}" for item in path_keywords)
        generated_parts.extend(f"type:{item}" for item in content_type_keywords)
        if min_duration_ms:
            generated_parts.append(f"duration:>{min_duration_ms}ms")
        include_errors = any(token in lower for token in ["错误", "异常", "失败", "error", "failed"]) or bool(status_ranges or status_codes)

        return {
            "generated_filter": " ".join(generated_parts) or text,
            "method": method,
            "status_codes": status_codes,
            "status_ranges": status_ranges,
            "domain_keywords": domain_keywords,
            "path_keywords": path_keywords,
            "content_type_keywords": content_type_keywords,
            "min_duration_ms": min_duration_ms,
            "body_keywords": body_keywords[:5],
            "include_errors": include_errors,
            "explanation": "本地自然语言筛选计划，可由 AI Provider 进一步优化。",
        }

    def apply_search_plan(self, requests: List[Dict[str, Any]], query: str, plan: Dict[str, Any]) -> List[Dict[str, Any]]:
        fallback_tokens = [token.lower() for token in re.split(r"[\s，,。]+", query or "") if len(token.strip()) >= 2]
        method = (plan.get("method") or "").upper()
        status_codes = {str(code) for code in plan.get("status_codes") or []}
        status_ranges = {str(item).lower() for item in plan.get("status_ranges") or []}
        domain_keywords = [str(item).lower() for item in plan.get("domain_keywords") or []]
        path_keywords = [str(item).lower().replace("*", "") for item in plan.get("path_keywords") or []]
        content_type_keywords = [str(item).lower() for item in plan.get("content_type_keywords") or []]
        body_keywords = [str(item).lower() for item in plan.get("body_keywords") or []]
        min_duration_ms = self._coerce_optional_int(plan.get("min_duration_ms"))
        include_errors = bool(plan.get("include_errors"))

        matches: List[Dict[str, Any]] = []
        for req in requests:
            if method and req.get("method") != method:
                continue
            status = req.get("response_status")
            status_text = str(status or "")
            if status_codes and status_text not in status_codes:
                continue
            if status_ranges and not self._status_in_ranges(status, status_ranges):
                continue
            if include_errors and not self._is_error(req):
                continue
            if min_duration_ms is not None and (req.get("response_time") or 0) < min_duration_ms:
                continue

            haystack = " ".join(
                [
                    str(req.get("url") or ""),
                    str(req.get("domain") or ""),
                    str(req.get("path") or ""),
                    str(req.get("response_content_type") or ""),
                    str(req.get("response_body_kind") or ""),
                    str(req.get("response_body") or "")[:2000],
                    str(req.get("request_body") or "")[:1000],
                ]
            ).lower()
            if domain_keywords and not any(item in str(req.get("domain") or "").lower() for item in domain_keywords):
                continue
            if path_keywords and not any(item and item in str(req.get("path") or req.get("url") or "").lower() for item in path_keywords):
                continue
            if content_type_keywords and not any(item in haystack for item in content_type_keywords):
                continue
            if body_keywords and not any(item in haystack for item in body_keywords):
                continue
            if not any([method, status_codes, status_ranges, domain_keywords, path_keywords, content_type_keywords, body_keywords, min_duration_ms, include_errors]):
                if fallback_tokens and not any(token in haystack for token in fallback_tokens):
                    continue

            matches.append(self._compact_request(req))
        return matches

    def _apply_provider_defaults(self, data: Dict[str, Any]) -> Dict[str, Any]:
        provider_type = (data.get("provider_type") or "openai").strip().lower()
        preset = PROVIDER_PRESETS.get(provider_type, PROVIDER_PRESETS["custom"])
        base_url = (data.get("base_url") or preset["base_url"]).strip().rstrip("/")
        model = (data.get("model") or preset["model"]).strip()
        name = (data.get("name") or preset["label"] or "AI Provider").strip()
        if not base_url:
            raise ValueError("base_url 不能为空")
        if not model:
            raise ValueError("model 不能为空")
        self._validate_base_url(base_url)
        return {**data, "name": name, "provider_type": provider_type, "base_url": base_url, "model": model}

    def provider_diagnostics(self, provider: Optional[AIProviderConfig]) -> List[Dict[str, str]]:
        """给前端展示的配置诊断，不阻断调用。"""
        if not provider:
            return []

        provider_type = (provider.provider_type or "").lower()
        model = (provider.model or "").strip()
        model_lower = model.lower()
        diagnostics: List[Dict[str, str]] = []

        if provider_type in {"bailian", "aliyun"} and model_lower.startswith("glm-"):
            diagnostics.append({
                "level": "warning",
                "code": "model_provider_mismatch",
                "message": "当前模型名看起来更像智谱 GLM 系列；百炼/DashScope 常用 qwen-plus、qwen-max、qwen-turbo 或平台实际开通的模型名。若生成失败，建议把模型改为 qwen-plus，或把 Provider 类型改为智谱 AI。",
                "recommended_model": PROVIDER_PRESETS["bailian"]["model"],
                "recommended_provider": "zhipu",
            })
        elif provider_type == "zhipu" and model_lower and not model_lower.startswith("glm-"):
            diagnostics.append({
                "level": "info",
                "code": "zhipu_model_hint",
                "message": "智谱 Provider 通常使用 glm-* 模型名；如果连接失败，请确认模型名是否与智谱控制台一致。",
                "recommended_model": PROVIDER_PRESETS["zhipu"]["model"],
            })
        elif provider_type == "openai" and model_lower.startswith(("qwen", "deepseek", "glm-")):
            diagnostics.append({
                "level": "info",
                "code": "openai_compatible_model_hint",
                "message": "OpenAI 原生 Provider 通常使用 gpt-* 或 o* 模型名；第三方 OpenAI-compatible 模型建议选择对应 Provider 或自定义兼容接口。",
            })

        return diagnostics

    def _retry_provider_with_recommended_model(
        self,
        provider: AIProviderConfig,
        result: Dict[str, Any],
    ) -> Optional[AIProviderConfig]:
        error_type = result.get("provider_error_type") or "unknown"
        if error_type in {"auth", "rate_limit", "missing_api_key", "disabled"}:
            return None

        for item in self.provider_diagnostics(provider):
            recommended_model = item.get("recommended_model")
            if item.get("code") == "model_provider_mismatch" and recommended_model and recommended_model != provider.model:
                retry_provider = copy(provider)
                retry_provider.model = recommended_model
                return retry_provider
        return None

    def _extract_method(self, text: str) -> Optional[str]:
        match = re.search(r"\b(GET|POST|PUT|PATCH|DELETE|OPTIONS|HEAD)\b", text, re.IGNORECASE)
        return match.group(1).upper() if match else None

    def _extract_status_code(self, text: str) -> Optional[int]:
        # URL path IDs and query values are not response status codes.
        without_urls = re.sub(r"https?://\S+|/[A-Za-z0-9_./*{}?=&:-]+", "", text)
        match = re.search(r"(?:返回|状态码|响应|status(?:\s+code)?)\s*[:：为]?\s*([1-5]\d{2})", without_urls, re.IGNORECASE)
        if not match:
            match = re.search(r"\b([1-5]\d{2})\b(?!\s*(?:条|个|毫秒|秒|ms\b|s\b|records?\b))", without_urls, re.IGNORECASE)
        return int(match.group(1)) if match else None

    def _extract_url_or_path(self, text: str) -> Optional[str]:
        match = re.search(r"https?://[^\s，。'\"`]+", text)
        if match:
            return match.group(0).rstrip(".,，。")
        path = re.search(r"(/[A-Za-z0-9_./*{}?=&:-]+)", text)
        if path:
            return path.group(1).rstrip(".,，。")
        return None

    def _infer_method(self, text: str) -> str:
        lower = (text or "").lower()
        if any(token in lower for token in ["login", "register", "submit", "post"]) or any(token in text for token in ["登录", "注册", "提交"]):
            return "POST"
        if any(token in lower for token in ["update", "modify", "put"]) or any(token in text for token in ["更新", "修改"]):
            return "PUT"
        if any(token in lower for token in ["delete", "remove"]) or any(token in text for token in ["删除", "移除"]):
            return "DELETE"
        return "GET"

    def _infer_url_pattern(self, text: str) -> str:
        lower = (text or "").lower()
        aliases = [
            (["login", "登录"], "*login*"),
            (["register", "注册"], "*register*"),
            (["user", "用户"], "*user*"),
            (["order", "订单"], "*order*"),
            (["pay", "payment", "支付"], "*pay*"),
            (["upload", "上传"], "*upload*"),
            (["search", "搜索"], "*search*"),
        ]
        for tokens, pattern in aliases:
            if any(token in lower or token in text for token in tokens):
                return pattern
        return "*"

    def _extract_delay_ms(self, text: str) -> int:
        match = re.search(r"(\d+(?:\.\d+)?)\s*(ms|毫秒|秒|s)", text, re.IGNORECASE)
        if not match:
            return 0
        value = float(match.group(1))
        unit = match.group(2).lower()
        if unit in {"秒", "s"}:
            value *= 1000
        return max(0, min(int(value), 30000))

    def _extract_min_duration_ms(self, text: str) -> Optional[int]:
        lower = (text or "").lower()
        match = re.search(r"(?:>|超过|大于|慢于|耗时)\s*(\d+(?:\.\d+)?)\s*(ms|毫秒|秒|s)?", lower)
        if not match and any(token in lower for token in ["慢接口", "慢请求", "很慢", "slow"]):
            return 1000
        if not match:
            return None
        value = float(match.group(1))
        unit = (match.group(2) or "ms").lower()
        if unit in {"秒", "s"}:
            value *= 1000
        return max(1, min(int(value), 120000))

    def _coerce_optional_int(self, value: Any) -> Optional[int]:
        if value in (None, "", False):
            return None
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None

    def _status_in_ranges(self, code: Any, ranges: Iterable[str]) -> bool:
        try:
            value = int(code)
        except (TypeError, ValueError):
            return "pending" in ranges or "other" in ranges
        for item in ranges:
            item = str(item).lower()
            if item == "4xx" and 400 <= value < 500:
                return True
            if item == "5xx" and 500 <= value < 600:
                return True
            if item == "3xx" and 300 <= value < 400:
                return True
            if item == "2xx" and 200 <= value < 300:
                return True
        return False

    def _mock_body_for_requirement(self, text: str, status: int) -> Dict[str, Any]:
        if status >= 500:
            return {"error": "服务端异常", "message": "服务端模拟异常"}
        if status in {401, 403}:
            return {"error": "鉴权失败", "message": "鉴权或权限不足"}
        if status == 404:
            return {"error": "资源不存在", "message": "资源不存在"}
        if status >= 400:
            return {"error": "请求参数错误", "message": "请求参数错误"}
        lower = (text or "").lower()
        if "login" in lower or "登录" in text:
            return {
                "success": True,
                "code": 0,
                "message": "登录成功",
                "data": {
                    "token": "mock-token-123456",
                    "user": {"id": 1, "name": "模拟用户"},
                },
            }
        return {"code": 200, "message": "成功", "data": {"mocked": True, "source": "netproxy-ai"}}

    def _command(self, intent: str, params: Dict[str, Any], confidence: float, explanation: str) -> Dict[str, Any]:
        return {"intent": intent, "params": params, "confidence": confidence, "explanation": explanation}

    def _validate_base_url(self, base_url: str) -> None:
        if base_url == "local://codex":
            return
        parsed = urlparse(base_url)
        if parsed.scheme == "https" and parsed.netloc:
            return
        if parsed.scheme == "http" and self._is_local_host(parsed.hostname or ""):
            return
        raise ValueError("base_url 仅允许 https，或本机 http://localhost / http://127.0.0.1")

    def _is_local_host(self, host: str) -> bool:
        host = host.strip().lower().strip("[]")
        if host == "localhost":
            return True
        try:
            ip = ipaddress.ip_address(host)
            return ip.is_loopback
        except ValueError:
            return False

    def _normalize_request_url(self, url: str, path: str, host: str) -> str:
        url = (url or "").strip()
        path = (path or "").strip()
        host = (host or "").strip()
        candidate = url or path
        if not candidate:
            return ""
        parsed = urlparse(candidate)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            return candidate
        if host and self._looks_like_relative_path(candidate):
            scheme = "http" if self._is_local_host(host.split(":", 1)[0]) else "https"
            return f"{scheme}://{host}{candidate if candidate.startswith('/') else f'/{candidate}'}"
        return candidate

    def _looks_like_relative_path(self, value: str) -> bool:
        value = (value or "").strip()
        if not value:
            return False
        first_part = value.split("/", 1)[0].split("?", 1)[0]
        if first_part in {"localhost"} or first_part.startswith("localhost:"):
            return False
        if "." in first_part:
            return False
        try:
            ipaddress.ip_address(first_part.strip("[]"))
            return False
        except ValueError:
            return True

    def _header_value(self, headers: Dict[str, Any], name: str) -> str:
        for key, value in (headers or {}).items():
            if str(key).lower() == name.lower() and value is not None:
                return str(value).strip()
        return ""

    def _clear_default(self, db: Session) -> None:
        db.query(AIProviderConfig).update({AIProviderConfig.is_default: False})

    def _ensure_one_default(self, db: Session) -> None:
        default_provider = (
            db.query(AIProviderConfig)
            .filter(AIProviderConfig.enabled.is_(True), AIProviderConfig.is_default.is_(True))
            .first()
        )
        if default_provider:
            return
        provider = db.query(AIProviderConfig).filter(AIProviderConfig.enabled.is_(True)).order_by(AIProviderConfig.id.asc()).first()
        if provider:
            provider.is_default = True
            db.commit()

    def _with_metadata(
        self,
        data: Dict[str, Any],
        source: str,
        provider_status: str,
        provider: Optional[AIProviderConfig],
        provider_error: Optional[str],
        provider_error_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        merged = dict(data)
        for key in (
            "source",
            "provider_status",
            "provider",
            "provider_error",
            "provider_error_type",
            "provider_diagnostics",
            "provider_model_retry",
        ):
            merged.pop(key, None)
        merged["source"] = source
        merged["provider_status"] = provider_status
        if provider:
            merged["provider"] = {
                "id": provider.id,
                "name": provider.name,
                "provider_type": provider.provider_type,
                "model": provider.model,
                "runtime_id": getattr(provider, 'runtime_id', None),
                "reasoning_effort": getattr(provider, 'reasoning_effort', None),
            }
            diagnostics = self.provider_diagnostics(provider)
            if diagnostics:
                merged["provider_diagnostics"] = diagnostics
        else:
            merged["provider"] = None
        if provider_error:
            merged["provider_error"] = provider_error
        if provider_error_type:
            merged["provider_error_type"] = provider_error_type
        return {"success": True, "data": merged}

    def _repair_ai_result(self, data: Dict[str, Any], fallback: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """Keep valid model fields while restoring missing or type-invalid contract fields."""
        repaired = dict(data)
        changed = False
        for key, fallback_value in fallback.items():
            if key in repaired and self._matches_contract_type(key, repaired[key], fallback_value):
                continue
            repaired[key] = deepcopy(fallback_value)
            changed = True
        return repaired, changed

    def _matches_contract_type(self, key: str, value: Any, fallback_value: Any) -> bool:
        if fallback_value is None:
            if value is None:
                return True
            if key == "method":
                return isinstance(value, str)
            if key == "min_duration_ms":
                return isinstance(value, (int, float)) and not isinstance(value, bool)
            return False
        if isinstance(fallback_value, bool):
            return isinstance(value, bool)
        if isinstance(fallback_value, (int, float)):
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if isinstance(fallback_value, dict):
            return isinstance(value, dict)
        if isinstance(fallback_value, list):
            return isinstance(value, list)
        if isinstance(fallback_value, str):
            return isinstance(value, str) and (not fallback_value.strip() or bool(value.strip()))
        return isinstance(value, type(fallback_value))

    def _system_message(self) -> Dict[str, str]:
        return {
            "role": "system",
            "content": (
                "你是资深接口测试、抓包分析和 Mock 平台助手。"
                "你只返回严格 JSON object，不输出 Markdown，不输出代码块。"
                "不要复述 Authorization、Cookie、Token、API Key 等敏感值。"
                "结论按影响从高到低排序，区分已观察事实与待验证假设。"
                "每条发现尽量给出请求 ID、路径、状态码或耗时证据，并附可执行建议和 0 到 1 的置信度。"
                "摘要保持简洁，建议控制在 3 到 6 条，避免空泛描述。"
            ),
        }

    def _sanitize_headers(self, headers: Dict[str, Any]) -> Dict[str, Any]:
        clean: Dict[str, Any] = {}
        for key, value in headers.items():
            key_text = str(key)
            if key_text.lower() in SENSITIVE_HEADER_NAMES or any(token in key_text.lower() for token in ("token", "secret", "key")):
                clean[key_text] = "***"
            else:
                clean[key_text] = self._truncate(self._safe_text(value), 600)
        return clean

    def _headers_without_auth(self, headers: Dict[str, Any]) -> Dict[str, Any]:
        return {key: value for key, value in headers.items() if str(key).lower() not in SENSITIVE_HEADER_NAMES}

    def _safe_text(self, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        try:
            return json.dumps(value, ensure_ascii=False)
        except TypeError:
            return str(value)

    def _truncate(self, value: str, limit: int) -> str:
        if len(value) <= limit:
            return value
        return value[:limit] + f"\n...[已截断 {len(value) - limit} 字符]"

    def _mask_api_key(self, api_key: Optional[str]) -> str:
        if not api_key:
            return ""
        if len(api_key) <= 10:
            return "***"
        return f"{api_key[:4]}...{api_key[-4:]}"

    def _status_from_code(self, code: Any) -> str:
        if code is None:
            return "pending"
        try:
            return "error" if int(code) >= 400 else "completed"
        except (TypeError, ValueError):
            return "pending"

    def _safe_status_code(self, code: Any, default: int) -> int:
        try:
            return int(code)
        except (TypeError, ValueError):
            return default

    def _is_error(self, req: Dict[str, Any]) -> bool:
        code = req.get("response_status")
        try:
            return (
                code is None
                or int(code) >= 400
                or req.get("status") == "error"
                or bool(self._extract_business_error(req.get("response_body")))
            )
        except (TypeError, ValueError):
            return True

    def _extract_business_error(self, response_body: Any) -> Optional[Dict[str, Any]]:
        data = self._parse_json_body(response_body)
        if not isinstance(data, dict):
            return None

        code = self._first_present(data, ("code", "errCode", "error_code", "statusCode", "errno"))
        message = self._first_present(data, ("msg", "message", "error", "error_msg", "errmsg"))
        if code is None and not message:
            return None

        if not self._business_code_is_error(code, message):
            return None

        request_id = self._first_present(data, ("request_id", "requestId", "trace_id", "traceId", "rid"))
        return {
            "code": code,
            "message": str(message or "").strip(),
            "request_id": request_id,
            "raw": data,
        }

    def _parse_json_body(self, response_body: Any) -> Any:
        if isinstance(response_body, (dict, list)):
            return response_body
        text = self._safe_text(response_body).strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if not match:
                return None
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None

    def _first_present(self, data: Dict[str, Any], keys: Iterable[str]) -> Any:
        for key in keys:
            if key in data and data[key] not in (None, ""):
                return data[key]
        return None

    def _business_code_is_error(self, code: Any, message: Any) -> bool:
        if code is None:
            message_text = str(message or "").lower()
            return any(token in message_text for token in ("error", "fail", "失败", "错误", "异常"))
        try:
            numeric = int(str(code))
            return numeric not in {0, 200}
        except (TypeError, ValueError):
            return str(code).lower() not in {"0", "ok", "success", "true"}

    def _business_error_title(self, request_data: Dict[str, Any], business_error: Dict[str, Any]) -> str:
        message = business_error.get("message") or "业务错误"
        code = business_error.get("code")
        path = str(request_data.get("path") or request_data.get("url") or "")
        if any(token in message for token in ("支付", "签约")) or any(token in path for token in ("pay", "payment", "order")):
            return f"支付/签约链路业务失败（code={code}）"
        return f"业务响应失败（code={code}）"

    def _business_error_evidence(self, business_error: Dict[str, Any]) -> str:
        parts = [f"业务 code={business_error.get('code')}"]
        if business_error.get("message"):
            parts.append(f"msg={business_error['message']}")
        if business_error.get("request_id"):
            parts.append(f"request_id={business_error['request_id']}")
        return "，".join(parts)

    def _business_error_suggestion(self, request_data: Dict[str, Any], business_error: Dict[str, Any]) -> str:
        message = str(business_error.get("message") or "")
        path = str(request_data.get("path") or request_data.get("url") or "")
        if any(token in message for token in ("支付", "签约")) or any(token in path for token in ("pay", "payment", "order")):
            return "优先按 request_id 追踪订单服务到支付中心的签约调用，核对用户签约状态、商户/渠道配置、签名参数、幂等单号和支付中心返回码。"
        return "按业务 code 和 request_id 查询服务端日志，确认业务前置条件、上游依赖和响应码映射。"

    def _business_error_severity(self, request_data: Dict[str, Any], business_error: Dict[str, Any]) -> str:
        message = str(business_error.get("message") or "")
        path = str(request_data.get("path") or request_data.get("url") or "")
        if any(token in message for token in ("支付", "签约")) or any(token in path for token in ("order/create", "pay", "payment")):
            return "high"
        return "medium"

    def _error_recommendations(
        self,
        request_data: Dict[str, Any],
        business_error: Optional[Dict[str, Any]],
    ) -> List[str]:
        if business_error:
            recommendations = [
                "将该请求保存为失败回归用例，断言 HTTP 200 下业务 code 不应为错误码",
                "结合场景录制回看下单前置接口，确认用户、权益、签约状态和订单幂等上下文",
            ]
            message = str(business_error.get("message") or "")
            path = str(request_data.get("path") or request_data.get("url") or "")
            if any(token in message for token in ("支付", "签约")) or any(token in path for token in ("order", "pay", "payment")):
                recommendations.insert(0, "用 request_id 在订单服务、支付中心和网关日志中串联一次完整链路")
                recommendations.append("为支付中心签约失败创建 Mock，分别覆盖成功、未签约、签名错误、渠道超时和重复下单")
            return recommendations
        return ["将该请求保存为 Mock 或测试用例，复现后再定位", "若是偶发问题，结合场景录制查看前置接口依赖"]

    def _cluster_errors(self, errors: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
        grouped: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        for req in errors:
            grouped[(str(req.get("domain")), str(req.get("response_status") or "pending"), str(req.get("path")))].append(req)
        clusters = []
        for (domain, status, path), items in sorted(grouped.items(), key=lambda pair: len(pair[1]), reverse=True)[:8]:
            clusters.append({
                "domain": domain,
                "status": status,
                "path": path,
                "count": len(items),
                "sample": self._compact_request(items[0]),
                "likely_reason": self.local_error_analysis(items[0])["summary"],
            })
        return clusters

    def _compact_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": req.get("id"),
            "method": req.get("method"),
            "url": req.get("url"),
            "domain": req.get("domain"),
            "path": req.get("path"),
            "status": req.get("response_status"),
            "request_body_kind": req.get("request_body_kind"),
            "request_content_type": req.get("request_content_type"),
            "request_body_size": req.get("request_body_size"),
            "request_body_truncated": req.get("request_body_truncated"),
            "response_body_kind": req.get("response_body_kind"),
            "response_content_type": req.get("response_content_type"),
            "response_body_size": req.get("response_body_size"),
            "response_body_truncated": req.get("response_body_truncated"),
            "source": req.get("source"),
            "replayed_from": req.get("replayed_from"),
            "replay_original_url": req.get("replay_original_url"),
            "replay_error": req.get("replay_error"),
            "response_time": req.get("response_time"),
            "summary": self._truncate(req.get("response_body") or "", 280),
        }

    def _traffic_patterns(self, requests: List[Dict[str, Any]], errors: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        patterns = []
        status_counter = Counter(str(req.get("response_status") or "pending") for req in requests)
        if status_counter.get("401", 0) + status_counter.get("403", 0) >= 3:
            patterns.append({"type": "auth_burst", "message": "短时间内出现多次鉴权失败，优先检查 Token、Cookie 或环境权限。"})
        if status_counter.get("404", 0) >= 3:
            patterns.append({"type": "route_mismatch", "message": "多次 404，可能是环境域名、路径版本或资源 id 不一致。"})
        if len(errors) >= max(3, len(requests) * 0.25):
            patterns.append({"type": "high_error_rate", "message": "异常请求占比较高，建议按域名和状态码聚类定位。"})
        return patterns

    def _traffic_recommendations(self, errors: List[Dict[str, Any]], slow: List[Dict[str, Any]]) -> List[str]:
        recommendations = ["将关键成功请求生成 P0 回归用例", "把高频异常接口保存为 Mock，固定复现条件"]
        if errors:
            recommendations.append("优先处理错误聚类最多的域名/路径")
        if slow:
            recommendations.append("对超过 1s 的接口补充性能基线和超时告警")
        return recommendations

    def _traffic_generated_cases(self, requests: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        cases: List[Dict[str, Any]] = []
        candidates = [req for req in requests if req.get("url")][-8:]
        for index, req in enumerate(candidates, start=1):
            case = self.local_test_cases(req)["cases"][0]
            status = req.get("response_status") or "pending"
            path = req.get("path") or urlparse(req.get("url") or "").path or "/"
            case["id"] = f"TC-T{index:03d}"
            case["source_id"] = str(req.get("id") or "")
            case["name"] = f"{req.get('method', 'GET')} {path} · {status}"
            case["category"] = "error_regression" if self._is_error(req) else case.get("category", "success")
            case["notes"] = f"来自流量分析样本：{req.get('domain') or ''}{path}"
            cases.append(case)
        return cases

    def _scenario_risks(self, payload: Dict[str, Any], requests: List[Dict[str, Any]]) -> List[str]:
        risks = []
        if not requests:
            risks.append("场景没有可分析的录制请求，需先完成录制。")
        if any(self._is_error(req) for req in requests):
            risks.append("场景中存在异常接口，回放稳定性可能受前置状态影响。")
        executions = payload.get("executions") or []
        if any(item.get("failed_requests", 0) for item in executions):
            risks.append("历史回放存在失败请求，建议查看差异详情并补充断言。")
        return risks or ["未发现明显场景风险，建议补充业务字段断言。"]

    def _request_risks(self, req: Dict[str, Any]) -> List[str]:
        risks = []
        if self._is_error(req):
            risks.append("当前样本为异常响应，成功路径断言需要另取 2xx 样本校准。")
        if not req.get("response_body"):
            risks.append("响应体为空或被截断，业务字段断言需要补充。")
        if (req.get("response_time") or 0) > 1000:
            risks.append("响应时间超过 1s，建议加入性能阈值。")
        return risks

    def _cause(self, title: str, evidence: str, suggestion: str, confidence: float) -> Dict[str, Any]:
        return {"title": title, "evidence": evidence, "suggestion": suggestion, "confidence": confidence}


ai_provider_service = AIProviderService()
