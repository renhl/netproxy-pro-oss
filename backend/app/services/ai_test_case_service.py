import json
import os
import re
import ssl
import time
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlencode, urlparse, urlunparse

import certifi
import httpx
from sqlalchemy.orm import Session

try:
    import truststore
except Exception:  # pragma: no cover - optional runtime fallback
    truststore = None

from app.models.ai_test_case import AITestCase


INVALID_CASE_URL_ERROR = "用例 URL 缺少协议，且无法从原抓包或 Host 头推断完整地址"
UNRESOLVED_TEMPLATE_ERROR = "用例请求仍包含未解析模板变量，无法安全执行"
UNRESOLVED_TEMPLATE_PATTERN = re.compile(r"\{\{\s*[^{}\r\n]+\s*\}\}|\$\{\s*[^{}\r\n]+\s*\}")


class AITestCaseService:
    """Persist and execute AI-generated interface test cases."""

    def list_cases(
        self,
        db: Session,
        status: Optional[str] = None,
        source_type: Optional[str] = None,
        keyword: Optional[str] = None,
        limit: int = 200,
    ) -> List[AITestCase]:
        query = db.query(AITestCase)
        if status:
            query = query.filter(AITestCase.status == status)
        if source_type:
            query = query.filter(AITestCase.source_type == source_type)
        if keyword:
            like = f"%{keyword}%"
            query = query.filter((AITestCase.name.like(like)) | (AITestCase.url.like(like)))
        return query.order_by(AITestCase.updated_at.desc(), AITestCase.id.desc()).limit(limit).all()

    def get_case(self, db: Session, case_id: int) -> Optional[AITestCase]:
        return db.query(AITestCase).filter(AITestCase.id == case_id).first()

    def create_cases(
        self,
        db: Session,
        cases: Iterable[Dict[str, Any]],
        source_type: str = "traffic",
        source_id: Optional[str] = None,
        provider: Optional[Dict[str, Any]] = None,
    ) -> List[AITestCase]:
        saved: List[AITestCase] = []
        raw_cases = [item for item in cases if isinstance(item, dict)]
        outer_source_id = (str(source_id).strip() or None) if source_id is not None else None
        for index, raw_case in enumerate(raw_cases, start=1):
            explicit_source_id = str(raw_case.get("source_id") or "").strip()
            case_source_id = explicit_source_id or outer_source_id
            base_url = self._resolve_source_base_url(db, source_type, case_source_id, [raw_case])
            normalized = self._normalize_case(raw_case, index, base_url)
            if not normalized["url"]:
                continue
            item = AITestCase(
                name=normalized["name"],
                source_type=source_type or "traffic",
                source_id=case_source_id,
                method=normalized["method"],
                url=normalized["url"],
                headers=normalized["headers"],
                request_body=normalized["request_body"],
                assertions=normalized["assertions"],
                expected=normalized["expected"],
                priority=normalized["priority"],
                category=normalized["category"],
                status=(
                    "ready"
                    if self._has_http_scheme(normalized["url"])
                    and not self._has_unresolved_request_template(
                        normalized["url"],
                        normalized["headers"],
                        normalized["request_body"],
                    )
                    else "draft"
                ),
                provider=provider,
                raw_case=raw_case,
            )
            db.add(item)
            saved.append(item)
        db.commit()
        for item in saved:
            db.refresh(item)
        return saved

    def delete_case(self, db: Session, case_item: AITestCase) -> None:
        db.delete(case_item)
        db.commit()

    async def run_case(self, db: Session, case_item: AITestCase, timeout_seconds: int = 30) -> Dict[str, Any]:
        started = time.perf_counter()
        result: Dict[str, Any]
        try:
            if self._has_unresolved_request_template(case_item.url, case_item.headers, case_item.request_body):
                raise ValueError(UNRESOLVED_TEMPLATE_ERROR)
            executable_url = self._resolve_case_run_url(db, case_item)
            if executable_url != case_item.url:
                case_item.url = executable_url
                db.commit()
                db.refresh(case_item)
            async with httpx.AsyncClient(
                timeout=max(3, min(timeout_seconds, 120)),
                verify=self._ssl_verify(executable_url),
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.request(
                    case_item.method,
                    executable_url,
                    headers=case_item.headers or {},
                    **self._body_kwargs(case_item),
                )
            duration_ms = int((time.perf_counter() - started) * 1000)
            result = self._evaluate_response(case_item, response, duration_ms)
        except Exception as exc:
            duration_ms = int((time.perf_counter() - started) * 1000)
            error = self._safe_error(exc)
            result = {
                "passed": False,
                "summary": f"请求执行失败：{error}",
                "duration_ms": duration_ms,
                "checks": [{"name": "request", "passed": False, "detail": error}],
                "error": error,
            }
            if error == INVALID_CASE_URL_ERROR:
                result["error_type"] = "invalid_url"
            elif error == UNRESOLVED_TEMPLATE_ERROR:
                result["error_type"] = "unresolved_template"

        case_item.last_run_status = "passed" if result.get("passed") else "failed"
        case_item.last_run_summary = result.get("summary")
        case_item.last_run_result = result
        case_item.last_run_at = datetime.utcnow()
        case_item.status = (
            "draft"
            if result.get("error_type") in {"invalid_url", "unresolved_template"}
            else case_item.last_run_status
        )
        case_item.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(case_item)
        return {"case": self.serialize(case_item), "result": result}

    async def run_cases(self, db: Session, cases: Iterable[AITestCase], timeout_seconds: int = 30) -> Dict[str, Any]:
        results: List[Dict[str, Any]] = []
        for case_item in cases:
            run_result = await self.run_case(db, case_item, timeout_seconds)
            results.append({"id": case_item.id, "success": True, **run_result})

        passed_count = sum(1 for item in results if item.get("result", {}).get("passed"))
        failed_count = len(results) - passed_count
        return {
            "results": results,
            "summary": {
                "total": len(results),
                "passed": passed_count,
                "failed": failed_count,
            },
        }

    def serialize(self, case_item: AITestCase) -> Dict[str, Any]:
        return {
            "id": case_item.id,
            "name": case_item.name,
            "source_type": case_item.source_type,
            "source_id": case_item.source_id,
            "method": case_item.method,
            "url": case_item.url,
            "headers": self._normalize_headers(case_item.headers),
            "request_body": case_item.request_body,
            "assertions": self._normalize_assertions(case_item.assertions),
            "expected": self._normalize_expected(case_item.expected),
            "priority": case_item.priority,
            "category": case_item.category,
            "status": case_item.status,
            "provider": case_item.provider,
            "raw_case": case_item.raw_case,
            "last_run_status": case_item.last_run_status,
            "last_run_summary": case_item.last_run_summary,
            "last_run_result": case_item.last_run_result,
            "last_run_at": case_item.last_run_at.isoformat() + "Z" if case_item.last_run_at else None,
            "created_at": case_item.created_at.isoformat() + "Z" if case_item.created_at else None,
            "updated_at": case_item.updated_at.isoformat() + "Z" if case_item.updated_at else None,
            "curl": self.to_curl(case_item),
        }

    def to_curl(self, case_item: AITestCase) -> str:
        parts = ["curl", "-X", case_item.method.upper(), json.dumps(case_item.url)]
        for name, value in (case_item.headers or {}).items():
            if value is None:
                continue
            parts.extend(["-H", json.dumps(f"{name}: {value}")])
        if case_item.request_body:
            parts.extend(["--data-raw", json.dumps(case_item.request_body)])
        return " ".join(parts)

    def _normalize_case(self, raw_case: Dict[str, Any], index: int, base_url: Optional[str] = None) -> Dict[str, Any]:
        request = raw_case.get("request") if isinstance(raw_case.get("request"), dict) else {}
        headers = self._normalize_headers(
            request.get("headers") if isinstance(request.get("headers"), dict) else raw_case.get("headers")
        )
        method = str(raw_case.get("method") or request.get("method") or "GET").upper()
        url = self._case_url(raw_case, request)
        url = self._append_query_params(
            url,
            request.get("query_params")
            or request.get("query")
            or raw_case.get("query_params")
            or raw_case.get("query"),
        )
        url = self._normalize_url(url, base_url=base_url, headers=headers)
        request_body = self._case_body(raw_case, request)
        assertions_raw = raw_case.get("assertions") if "assertions" in raw_case else raw_case.get("checks")
        assertions = self._normalize_assertions(assertions_raw)
        expected = self._normalize_expected(raw_case.get("expected"), raw_case=raw_case)
        assertion_expected = self._expected_from_assertions(assertions_raw, include_body_text=not bool(expected))
        expected = self._merge_expected(expected, assertion_expected)
        if not assertions:
            assertions = self._assertions_from_expected(expected)
        return {
            "name": str(raw_case.get("name") or f"AI 用例 {index}").strip()[:255],
            "method": method[:10],
            "url": url,
            "headers": headers,
            "request_body": request_body,
            "assertions": assertions,
            "expected": expected,
            "priority": str(raw_case.get("priority") or "P1")[:20],
            "category": str(raw_case.get("category") or raw_case.get("type") or "regression")[:80],
        }

    def _case_url(self, raw_case: Dict[str, Any], request: Dict[str, Any]) -> str:
        candidates = [
            raw_case.get("url"),
            request.get("url"),
            raw_case.get("path"),
            request.get("path"),
            raw_case.get("endpoint"),
            request.get("endpoint"),
            raw_case.get("source_url"),
            raw_case.get("original_url"),
            request.get("source_url"),
            request.get("original_url"),
        ]
        for candidate in candidates:
            text = str(candidate or "").strip()
            if text:
                return text
        return ""

    def _case_body(self, raw_case: Dict[str, Any], request: Dict[str, Any]) -> Optional[str]:
        if "body" in request:
            body = request.get("body")
        elif "request_body" in raw_case:
            body = raw_case.get("request_body")
        else:
            body = raw_case.get("body")
        if body is None:
            return None
        if isinstance(body, str):
            return body
        try:
            return json.dumps(body, ensure_ascii=False)
        except TypeError:
            return str(body)

    def _normalize_headers(self, headers: Any) -> Dict[str, str]:
        if not isinstance(headers, dict):
            return {}
        normalized: Dict[str, str] = {}
        for key, value in headers.items():
            if value is None:
                continue
            normalized[str(key)] = str(value)
        return normalized

    def _normalize_assertions(self, assertions: Any) -> List[str]:
        normalized: List[str] = []
        for item in self._flatten_items(assertions):
            text = self._assertion_to_text(item)
            if text and text not in normalized:
                normalized.append(text)
        return normalized

    def _flatten_items(self, value: Any) -> List[Any]:
        if value in (None, "", [], {}):
            return []
        if isinstance(value, list):
            items: List[Any] = []
            for item in value:
                items.extend(self._flatten_items(item))
            return items
        return [value]

    def _assertion_to_text(self, assertion: Any) -> str:
        if assertion is None:
            return ""
        if isinstance(assertion, str):
            return assertion.strip()
        if isinstance(assertion, dict):
            name = assertion.get("name") or assertion.get("type") or assertion.get("field") or assertion.get("target") or "assertion"
            operator = assertion.get("operator") or assertion.get("op") or assertion.get("condition") or ""
            expected = (
                assertion.get("expected")
                if "expected" in assertion
                else assertion.get("value", assertion.get("contains", assertion.get("body_contains", "")))
            )
            detail_parts = [str(name).strip()]
            if operator:
                detail_parts.append(str(operator).strip())
            if expected not in (None, "", [], {}):
                detail_parts.append(self._safe_json_text(expected))
            return " ".join(part for part in detail_parts if part).strip()
        return str(assertion).strip()

    def _safe_json_text(self, value: Any) -> str:
        if isinstance(value, str):
            return value
        try:
            return json.dumps(value, ensure_ascii=False)
        except TypeError:
            return str(value)

    def _normalize_expected(self, expected: Any, raw_case: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        normalized = self._expected_from_value(expected, allow_body_text=True)
        if raw_case:
            normalized = self._merge_expected(normalized, self._expected_from_legacy_case_fields(raw_case))
        return normalized

    def _expected_from_value(self, value: Any, allow_body_text: bool) -> Dict[str, Any]:
        if value in (None, "", [], {}):
            return {}
        if isinstance(value, dict):
            return self._expected_from_dict(value)
        if isinstance(value, list):
            merged: Dict[str, Any] = {}
            body_tokens: List[str] = []
            for item in value:
                if isinstance(item, dict):
                    merged = self._merge_expected(merged, self._expected_from_dict(item))
                    continue
                status = self._normalize_status_expectation(item)
                if status is not None and "status_code" not in merged:
                    merged["status_code"] = status
                    continue
                if item not in (None, ""):
                    body_tokens.append(str(item).strip())
            if allow_body_text and body_tokens:
                merged = self._merge_expected(merged, {"body_contains": body_tokens})
            return merged
        if allow_body_text:
            text = str(value).strip()
            text_expected = self._expected_from_text(text, allow_body_text=True)
            if text_expected:
                return text_expected
            status = self._normalize_status_expectation(value)
            if status is not None:
                return {"status_code": status}
            if text:
                return {"body_contains": [text]}
        status = self._normalize_status_expectation(value)
        if status is not None:
            return {"status_code": status}
        return {}

    def _expected_from_dict(self, value: Dict[str, Any]) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        status_keys = {
            "status",
            "status_code",
            "statusCode",
            "http_status",
            "httpStatus",
            "expected_status",
            "expectedStatus",
            "response_status",
            "responseStatus",
        }
        for key in status_keys:
            if key in value:
                status = self._normalize_status_expectation(value.get(key))
                if status is not None:
                    result["status_code"] = status
                    break

        body_keys = {
            "body_contains",
            "bodyContains",
            "contains",
            "response_contains",
            "responseContains",
            "text_contains",
            "textContains",
            "body",
        }
        for key in body_keys:
            if key in value:
                tokens = self._normalize_contains(value.get(key))
                if tokens:
                    result["body_contains"] = tokens
                    break

        headers = value.get("headers") or value.get("response_headers") or value.get("responseHeaders")
        if isinstance(headers, dict):
            result["headers"] = self._normalize_headers(headers)

        for key, item in value.items():
            if key in status_keys or key in body_keys or key in {"headers", "response_headers", "responseHeaders"}:
                continue
            if item not in (None, "", [], {}):
                result[key] = item
        return result

    def _expected_from_legacy_case_fields(self, raw_case: Dict[str, Any]) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for key in ("expected_status", "expectedStatus", "status_code", "response_status"):
            if key in raw_case:
                status = self._normalize_status_expectation(raw_case.get(key))
                if status is not None:
                    result["status_code"] = status
                    break
        for key in ("body_contains", "bodyContains", "response_contains", "responseContains"):
            if key in raw_case:
                tokens = self._normalize_contains(raw_case.get(key))
                if tokens:
                    result["body_contains"] = tokens
                    break
        headers = raw_case.get("expected_headers") or raw_case.get("expectedHeaders")
        if isinstance(headers, dict):
            result["headers"] = self._normalize_headers(headers)
        return result

    def _expected_from_assertions(self, assertions: Any, include_body_text: bool = False) -> Dict[str, Any]:
        merged: Dict[str, Any] = {}
        for item in self._flatten_items(assertions):
            if isinstance(item, dict):
                merged = self._merge_expected(merged, self._expected_from_assertion_dict(item))
            elif isinstance(item, str):
                merged = self._merge_expected(
                    merged,
                    self._expected_from_text(item, allow_body_text=include_body_text),
                )
        return merged

    def _expected_from_assertion_dict(self, assertion: Dict[str, Any]) -> Dict[str, Any]:
        result: Dict[str, Any] = self._expected_from_dict(assertion)
        target = " ".join(
            str(assertion.get(key) or "")
            for key in ("type", "name", "field", "target", "check", "assertion")
        ).lower()
        candidate = (
            assertion.get("expected")
            if "expected" in assertion
            else assertion.get("value", assertion.get("contains", assertion.get("body_contains")))
        )
        if any(token in target for token in ("status", "状态码", "http")):
            status = self._normalize_status_expectation(candidate)
            if status is not None:
                result["status_code"] = status
        if any(token in target for token in ("body", "contains", "响应体", "包含")):
            tokens = self._normalize_contains(candidate)
            if tokens:
                result = self._merge_expected(result, {"body_contains": tokens})
        if "content-type" in target:
            tokens = self._normalize_contains(candidate)
            if tokens:
                result = self._merge_expected(result, {"headers": {"content-type": tokens[0]}})
        return result

    def _expected_from_text(self, text: str, allow_body_text: bool) -> Dict[str, Any]:
        text = (text or "").strip()
        if not text:
            return {}
        result: Dict[str, Any] = {}
        if re.search(r"(status|状态码|http|返回)", text, re.IGNORECASE):
            matches = re.findall(r"(?<!\d)([1-5]\d{2})(?!\d)", text)
            if matches:
                values = [int(item) for item in matches]
                result["status_code"] = values if len(values) > 1 else values[0]
        if allow_body_text:
            tokens = self._extract_contains_terms(text)
            if tokens:
                result["body_contains"] = tokens
        return result

    def _extract_contains_terms(self, text: str) -> List[str]:
        terms: List[str] = []
        for match in re.finditer(
            r"(?:body_contains|contains?|include[sd]?|包含|含有|命中)\s*[:：]?\s*[\"'“”]?([^,，;；。\n\"'“”]+)",
            text,
            re.IGNORECASE,
        ):
            token = match.group(1).strip()
            if token and token not in terms:
                terms.append(token)
        return terms

    def _merge_expected(self, base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
        merged = dict(base or {})
        for key, value in (extra or {}).items():
            if value in (None, "", [], {}):
                continue
            if key == "status_code":
                status = self._normalize_status_expectation(value)
                if status is not None and "status_code" not in merged:
                    merged["status_code"] = status
            elif key == "body_contains":
                tokens = self._normalize_contains(value)
                existing = self._normalize_contains(merged.get("body_contains"))
                for token in tokens:
                    if token not in existing:
                        existing.append(token)
                if existing:
                    merged["body_contains"] = existing
            elif key == "headers":
                if isinstance(value, dict):
                    headers = dict(merged.get("headers") or {})
                    headers.update(self._normalize_headers(value))
                    if headers:
                        merged["headers"] = headers
            else:
                merged[key] = value
        return merged

    def _normalize_status_expectation(self, value: Any) -> Any:
        if isinstance(value, bool) or value in (None, "", [], {}):
            return None
        if isinstance(value, list):
            values = [self._coerce_status(item) for item in value]
            values = [item for item in values if 100 <= item <= 599]
            return values or None
        if isinstance(value, (int, float)):
            status = int(value)
            return status if 100 <= status <= 599 else None
        text = str(value).strip()
        matches = re.findall(r"(?<!\d)([1-5]\d{2})(?!\d)", text)
        if not matches:
            return None
        values = [int(item) for item in matches]
        return values if len(values) > 1 else values[0]

    def _normalize_contains(self, value: Any) -> List[str]:
        if value in (None, "", [], {}):
            return []
        if isinstance(value, list):
            tokens: List[str] = []
            for item in value:
                tokens.extend(self._normalize_contains(item))
            return tokens
        if isinstance(value, dict):
            return [json.dumps(value, ensure_ascii=False)]
        text = str(value).strip()
        return [text] if text else []

    def _assertions_from_expected(self, expected: Dict[str, Any]) -> List[str]:
        assertions: List[str] = []
        if "status_code" in expected:
            assertions.append(f"HTTP 状态码为 {expected['status_code']}")
        body_contains = self._normalize_contains(expected.get("body_contains"))
        if body_contains:
            assertions.append(f"响应体包含 {', '.join(body_contains)}")
        headers = expected.get("headers")
        if isinstance(headers, dict) and headers.get("content-type"):
            assertions.append(f"响应 Content-Type 包含 {headers['content-type']}")
        return assertions

    def _resolve_case_run_url(self, db: Session, case_item: AITestCase) -> str:
        base_url = self._resolve_source_base_url(
            db,
            case_item.source_type,
            case_item.source_id,
            [case_item.raw_case] if isinstance(case_item.raw_case, dict) else [],
        )
        url = self._normalize_url(case_item.url, base_url=base_url, headers=case_item.headers or {})
        if not self._has_http_scheme(url):
            raise ValueError(INVALID_CASE_URL_ERROR)
        return url

    def _resolve_source_base_url(
        self,
        db: Session,
        source_type: Optional[str],
        source_id: Optional[str],
        raw_cases: Iterable[Dict[str, Any]],
    ) -> Optional[str]:
        for raw_case in raw_cases:
            if not isinstance(raw_case, dict):
                continue
            for candidate in self._candidate_case_urls(raw_case):
                base = self._origin_from_url(candidate)
                if base:
                    return base

        source_id_text = str(source_id or "").strip()
        if not source_id_text:
            return None

        if (source_type or "") in {"request", "traffic"}:
            try:
                from app.services.proxy_service import proxy_service

                request_data = proxy_service.request_index.get(source_id_text)
                if request_data:
                    base = self._origin_from_url(str(request_data.get("url") or ""))
                    if base:
                        return base
            except Exception:
                pass

            try:
                from app.models.request import Request

                request_record = db.query(Request).filter(Request.id == int(source_id_text)).first()
                if request_record:
                    base = self._origin_from_url(str(request_record.url or ""))
                    if base:
                        return base
            except Exception:
                pass
        return None

    def _candidate_case_urls(self, raw_case: Dict[str, Any]) -> List[str]:
        request = raw_case.get("request") if isinstance(raw_case.get("request"), dict) else {}
        candidates = [
            raw_case.get("url"),
            raw_case.get("path"),
            raw_case.get("source_url"),
            raw_case.get("original_url"),
            request.get("url"),
            request.get("path"),
            request.get("source_url"),
            request.get("original_url"),
        ]
        return [str(item).strip() for item in candidates if str(item or "").strip()]

    def _origin_from_url(self, url: str) -> Optional[str]:
        normalized = self._normalize_host_like_url(url)
        parsed = urlparse(normalized)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}"
        return None

    def _normalize_url(
        self,
        url: str,
        base_url: Optional[str] = None,
        headers: Optional[Dict[str, Any]] = None,
    ) -> str:
        url = str(url or "").strip()
        if not url:
            return ""
        if self._has_http_scheme(url):
            return url

        host = self._header_value(headers or {}, "host")
        if host and self._is_relative_path(url):
            scheme = "http" if self._is_local_host(host) else "https"
            return f"{scheme}://{host}{self._ensure_leading_slash(url)}"

        if base_url and self._is_relative_path(url):
            parsed_base = urlparse(base_url)
            if parsed_base.scheme and parsed_base.netloc:
                return urlunparse((parsed_base.scheme, parsed_base.netloc, self._ensure_leading_slash(url), "", "", ""))

        return self._normalize_host_like_url(url)

    def _normalize_host_like_url(self, url: str) -> str:
        if self._has_http_scheme(url):
            return url
        first_part = url.split("/", 1)[0].split("?", 1)[0]
        if first_part in {"localhost"} or first_part.startswith("localhost:") or self._looks_like_ip_or_domain(first_part):
            scheme = "http" if self._is_local_host(first_part) else "https"
            return f"{scheme}://{url}"
        return url

    def _append_query_params(self, url: str, query: Any) -> str:
        if not url or not query or "?" in url:
            return url
        if isinstance(query, str):
            query_text = query.lstrip("?")
        elif isinstance(query, dict):
            query_text = urlencode(query, doseq=True)
        else:
            return url
        if not query_text:
            return url
        return f"{url}?{query_text}"

    def _has_http_scheme(self, url: str) -> bool:
        parsed = urlparse(str(url or "").strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)

    def _has_unresolved_request_template(self, url: Any, headers: Any, request_body: Any) -> bool:
        return any(self._contains_unresolved_template(value) for value in (url, headers, request_body))

    def _contains_unresolved_template(self, value: Any) -> bool:
        if isinstance(value, str):
            return bool(UNRESOLVED_TEMPLATE_PATTERN.search(value))
        if isinstance(value, dict):
            return any(
                self._contains_unresolved_template(key) or self._contains_unresolved_template(item)
                for key, item in value.items()
            )
        if isinstance(value, (list, tuple, set)):
            return any(self._contains_unresolved_template(item) for item in value)
        return False

    def _header_value(self, headers: Dict[str, Any], name: str) -> str:
        for key, value in headers.items():
            if str(key).lower() == name.lower() and value is not None:
                return str(value).strip()
        return ""

    def _looks_like_ip_or_domain(self, value: str) -> bool:
        if not value:
            return False
        host = value.rsplit(":", 1)[0].strip("[]")
        if host == "localhost":
            return True
        if host.count(".") >= 1:
            return True
        return host.isdigit()

    def _is_relative_path(self, value: str) -> bool:
        value = str(value or "").strip()
        if not value or self._has_http_scheme(value):
            return False
        first_part = value.split("/", 1)[0].split("?", 1)[0]
        return not self._looks_like_ip_or_domain(first_part)

    def _ensure_leading_slash(self, value: str) -> str:
        value = str(value or "").strip()
        return value if value.startswith("/") else f"/{value}"

    def _is_local_host(self, value: str) -> bool:
        host = value.rsplit(":", 1)[0].strip("[]").lower()
        return host in {"localhost", "127.0.0.1", "::1"} or host.startswith("127.")

    def _body_kwargs(self, case_item: AITestCase) -> Dict[str, Any]:
        if case_item.method.upper() in {"GET", "HEAD"} or not case_item.request_body:
            return {}
        content_type = ""
        for name, value in (case_item.headers or {}).items():
            if str(name).lower() == "content-type":
                content_type = str(value).lower()
                break
        if isinstance(case_item.request_body, (dict, list)):
            return {"json": case_item.request_body} if "json" in content_type else {"content": json.dumps(case_item.request_body, ensure_ascii=False)}
        if "json" in content_type:
            try:
                return {"json": json.loads(case_item.request_body)}
            except (TypeError, json.JSONDecodeError):
                return {"content": str(case_item.request_body)}
        return {"content": case_item.request_body}

    def _evaluate_response(self, case_item: AITestCase, response: httpx.Response, duration_ms: int) -> Dict[str, Any]:
        expected = self._normalize_expected(case_item.expected)
        checks: List[Dict[str, Any]] = []
        expected_status = expected.get("status_code")
        if expected_status is not None:
            allowed = expected_status if isinstance(expected_status, list) else [expected_status]
            passed = response.status_code in {self._coerce_status(item) for item in allowed}
            checks.append({
                "name": "status_code",
                "passed": passed,
                "detail": f"期望 {allowed}，实际 {response.status_code}",
            })
        else:
            passed = response.status_code < 500
            checks.append({"name": "status_code", "passed": passed, "detail": f"实际 {response.status_code}"})

        body_text = response.text[:200000]
        body_contains = expected.get("body_contains")
        if isinstance(body_contains, list) and body_contains:
            tokens = [str(item) for item in body_contains if str(item).strip()]
            matched = [token for token in tokens if token.lower() in body_text.lower()]
            checks.append({
                "name": "body_contains",
                "passed": bool(matched),
                "detail": f"命中 {matched or []}；候选 {tokens}",
            })

        expected_headers = expected.get("headers")
        if isinstance(expected_headers, dict) and expected_headers.get("content-type"):
            actual_content_type = response.headers.get("content-type", "")
            expected_content_type = str(expected_headers["content-type"]).split(";")[0].lower()
            checks.append({
                "name": "content_type",
                "passed": expected_content_type in actual_content_type.lower(),
                "detail": f"期望包含 {expected_content_type}，实际 {actual_content_type}",
            })

        passed = all(item["passed"] for item in checks)
        summary = "用例通过" if passed else "用例未通过"
        return {
            "passed": passed,
            "summary": summary,
            "duration_ms": duration_ms,
            "status_code": response.status_code,
            "headers": dict(response.headers),
            "body_preview": body_text[:4000],
            "checks": checks,
        }

    def _coerce_status(self, value: Any) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return -1

    def _safe_error(self, exc: Exception) -> str:
        return str(exc).replace("\n", " ")[:500]

    def _ssl_verify(self, url: str) -> Any:
        if os.getenv("NETPROXY_TEST_SSL_VERIFY", "1").lower() in {"0", "false", "no"}:
            return False
        parsed = urlparse((url or "").strip())
        if parsed.scheme == "http":
            return False
        explicit_bundle = os.getenv("NETPROXY_TEST_CA_BUNDLE") or os.getenv("NETPROXY_AI_CA_BUNDLE")
        if explicit_bundle and os.path.exists(explicit_bundle):
            return explicit_bundle
        if truststore is not None:
            return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ca_bundle = os.getenv("NETPROXY_AI_CA_FALLBACK") or certifi.where()
        return ca_bundle if ca_bundle and os.path.exists(ca_bundle) else True


ai_test_case_service = AITestCaseService()
