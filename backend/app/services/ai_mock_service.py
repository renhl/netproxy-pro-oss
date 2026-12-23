import json
from typing import Any, Dict

from fastapi import HTTPException

from app.services.ai_provider_service import ai_provider_service


class AIMockService:
    """AI 生成 Mock 数据服务。

    走统一 AI Provider；未配置 API Key 时返回本地兜底数据。
    """

    async def generate_mock_data(
        self,
        description: str,
        data_type: str = "response",
        method: str = "GET",
        url_pattern: str = "",
        provider_id: int | None = None,
    ) -> Dict[str, Any]:
        try:
            prompt = self._build_prompt(description, data_type, method, url_pattern)
            fallback = self._get_default_mock_data(data_type)
            data = await ai_provider_service.generate_mock_json(prompt, fallback, provider_id)
            normalized = self._normalize_mock_data(data, data_type)
            normalized["generation"] = {key: data.get(key) for key in ("source", "provider_status", "provider_error", "provider")}
            return normalized
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"AI 生成 Mock 数据失败: {str(exc)}") from exc

    async def generate_request_data(
        self,
        interface_name: str,
        method: str,
        url: str,
        description: str = "",
    ) -> Dict[str, Any]:
        data = await self.generate_mock_data(
            description=f"{interface_name}\n{description}",
            data_type="request",
            method=method,
            url_pattern=url,
        )
        return {
            "request_headers": data.get("headers", {}),
            "request_body": self._body_to_text(data.get("body", {})),
        }

    async def generate_response_data(
        self,
        interface_name: str,
        method: str,
        url: str,
        description: str = "",
    ) -> Dict[str, Any]:
        data = await self.generate_mock_data(
            description=f"{interface_name}\n{description}",
            data_type="response",
            method=method,
            url_pattern=url,
        )
        return {
            "response_status": data.get("status_code", 200),
            "response_headers": data.get("headers", {"Content-Type": "application/json"}),
            "response_body": self._body_to_text(data.get("body", data)),
        }

    def _build_prompt(self, description: str, data_type: str, method: str, url_pattern: str) -> str:
        if data_type == "response":
            return f"""
请根据以下描述生成一个 HTTP {method} 接口的 Mock 响应数据：

接口描述：{description}
URL 模式：{url_pattern}

要求：
- 只返回 JSON object，不要输出 Markdown
- 字段必须是 status_code、headers、body
- body 内只放业务响应体，字段名和层级尽量贴合接口描述
- 数据值真实可信，不要包含真实密钥、手机号、身份证等敏感数据

示例格式：
{{
  "status_code": 200,
  "headers": {{"Content-Type": "application/json"}},
  "body": {{"code": 200, "message": "成功", "data": {{}}}}
}}
"""
        return f"""
请根据以下描述生成一个 HTTP {method} 接口的 Mock 请求数据：

接口描述：{description}
URL 模式：{url_pattern}

要求：
- 只返回 JSON object，不要输出 Markdown
- 字段必须是 headers、body
- body 内放完整请求参数
- 数据值真实可信，不要包含真实密钥、手机号、身份证等敏感数据

示例格式：
{{
  "headers": {{"Content-Type": "application/json"}},
  "body": {{"name": "示例请求"}}
}}
"""

    def _normalize_mock_data(self, data: Dict[str, Any], data_type: str) -> Dict[str, Any]:
        if data_type == "response":
            if "body" not in data:
                return {
                    "status_code": data.get("status_code", 200),
                    "headers": data.get("headers", {"Content-Type": "application/json"}),
                    "body": {key: value for key, value in data.items() if key not in {"status_code", "headers"}},
                }
            return {
                "status_code": data.get("status_code", 200),
                "headers": data.get("headers", {"Content-Type": "application/json"}),
                "body": data.get("body", {}),
            }

        if "body" not in data:
            return {
                "headers": data.get("headers", {"Content-Type": "application/json"}),
                "body": {key: value for key, value in data.items() if key != "headers"},
            }
        return {
            "headers": data.get("headers", {"Content-Type": "application/json"}),
            "body": data.get("body", {}),
        }

    def _body_to_text(self, body: Any) -> str:
        if isinstance(body, str):
            return body
        return json.dumps(body, ensure_ascii=False, indent=2)

    def _get_default_mock_data(self, data_type: str) -> Dict[str, Any]:
        if data_type == "response":
            return {
                "status_code": 200,
                "headers": {"Content-Type": "application/json"},
                    "body": {
                        "code": 200,
                        "message": "成功",
                        "data": {
                        "id": 1,
                        "name": "示例数据",
                        "created_at": "2024-01-01T00:00:00Z",
                    },
                },
            }
        return {
            "headers": {"Content-Type": "application/json"},
            "body": {
                "name": "示例请求",
                "description": "这是一个示例请求参数",
            },
        }
