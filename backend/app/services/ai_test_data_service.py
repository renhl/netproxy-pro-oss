from typing import Any, Dict, Optional

from fastapi import HTTPException

from app.services.ai_provider_service import ai_provider_service


class AITestDataService:
    """AI 生成测试数据服务。"""

    async def generate_test_scenarios(
        self,
        description: str,
        data_type: str = "response",
        method: str = "GET",
        url_pattern: str = "",
        existing_fields: Optional[Dict[str, Any]] = None,
        provider_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        try:
            prompt = self._build_test_scenarios_prompt(description, data_type, method, url_pattern, existing_fields)
            fallback = self._get_default_test_scenarios()
            return await ai_provider_service.generate_mock_json(prompt, fallback, provider_id)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"AI 生成测试数据失败: {str(exc)}") from exc

    def _build_test_scenarios_prompt(
        self,
        description: str,
        data_type: str,
        method: str,
        url_pattern: str,
        existing_fields: Optional[Dict[str, Any]] = None,
    ) -> str:
        fields_info = existing_fields or "未提供字段信息，请根据接口描述推断合理字段和类型"
        if data_type == "response":
            return f"""
请根据以下信息生成 HTTP {method} 接口响应测试数据，覆盖 success、param_error、auth_error、business_error、system_error。

接口描述：{description}
URL 模式：{url_pattern}
字段信息：{fields_info}

要求：
- 只返回 JSON object，不要输出 Markdown
- 每个场景包含 status_code、headers、body
- 错误场景要有可定位原因的 code/message
- 不要包含真实密钥、手机号、身份证等敏感数据
"""
        return f"""
请根据以下信息生成 HTTP {method} 接口请求测试数据，覆盖 normal、boundary、invalid、missing、format_error。

接口描述：{description}
URL 模式：{url_pattern}
字段信息：{fields_info}

要求：
- 只返回 JSON object，不要输出 Markdown
- 每个场景包含 headers、body
- 异常场景体现缺失必填、类型错误、边界值、格式错误
- 不要包含真实密钥、手机号、身份证等敏感数据
"""

    def _get_default_test_scenarios(self) -> Dict[str, Any]:
        return {
            "success": {
                "status_code": 200,
                "headers": {"Content-Type": "application/json"},
                "body": {"code": 200, "message": "成功", "data": {"id": 1, "name": "示例数据"}},
            },
            "param_error": {
                "status_code": 400,
                "headers": {"Content-Type": "application/json"},
                "body": {"code": 400, "message": "参数错误", "data": None},
            },
            "auth_error": {
                "status_code": 401,
                "headers": {"Content-Type": "application/json"},
                "body": {"code": 401, "message": "未授权", "data": None},
            },
            "business_error": {
                "status_code": 422,
                "headers": {"Content-Type": "application/json"},
                "body": {"code": 422, "message": "业务错误", "data": None},
            },
            "system_error": {
                "status_code": 500,
                "headers": {"Content-Type": "application/json"},
                "body": {"code": 500, "message": "系统错误", "data": None},
            },
        }
