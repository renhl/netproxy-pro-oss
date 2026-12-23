import hashlib
import json
from collections import Counter, defaultdict
from typing import Any, Dict, List


class AIContextService:
    """Builds compact, budgeted traffic context for AI tasks."""

    DEFAULT_MAX_CHARS = 12000

    def build_traffic_context(
        self,
        requests: List[Dict[str, Any]],
        scope: str,
        max_chars: int = DEFAULT_MAX_CHARS,
    ) -> Dict[str, Any]:
        total = len(requests)
        status_distribution = Counter(str(req.get("response_status") or "pending") for req in requests)
        domain_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: {"count": 0, "error_count": 0})
        errors = 0

        for req in requests:
            domain = str(req.get("domain") or "unknown")
            domain_counts[domain]["count"] += 1
            if self._is_error(req):
                errors += 1
                domain_counts[domain]["error_count"] += 1

        top_domains = [
            {"domain": domain, **metrics}
            for domain, metrics in sorted(domain_counts.items(), key=lambda item: item[1]["count"], reverse=True)[:8]
        ]
        recent = [self._compact_request(req) for req in requests[-20:]]
        context = {
            "summary": f"{scope} 共 {total} 条请求，异常 {errors} 条。",
            "scope": scope,
            "traffic_overview": {
                "total": total,
                "error_count": errors,
                "error_rate": round(errors / total, 4) if total else 0,
                "status_distribution": dict(status_distribution),
                "top_domains": top_domains,
            },
            "recent_requests": recent,
        }
        context = self.apply_budget(context, max_chars)
        context["context_hash"] = self.hash_context(context)
        return context

    def apply_budget(self, context: Dict[str, Any], max_chars: int) -> Dict[str, Any]:
        compact = json.loads(json.dumps(context, ensure_ascii=False))
        if self._estimate_chars(compact) <= max_chars:
            return compact

        if len(compact.get("recent_requests", [])) > 10:
            compact["recent_requests"] = compact["recent_requests"][-10:]
        if self._estimate_chars(compact) <= max_chars:
            return compact

        if len(compact.get("recent_requests", [])) > 5:
            compact["recent_requests"] = compact["recent_requests"][-5:]
        if self._estimate_chars(compact) <= max_chars:
            return compact

        for item in compact.get("recent_requests", []):
            item["request_body"] = self._truncate(item.get("request_body") or "", 240)
            item["response_body"] = self._truncate(item.get("response_body") or "", 240)
            item["headers"] = {}
            item["response_headers"] = {}

        if self._estimate_chars(compact) <= max_chars:
            return compact

        compact["recent_requests"] = [
            {
                "id": item.get("id"),
                "method": item.get("method"),
                "url": self._truncate(item.get("url") or "", 220),
                "status": item.get("response_status"),
                "response_time": item.get("response_time"),
            }
            for item in compact.get("recent_requests", [])[-5:]
        ]
        return compact

    def hash_context(self, context: Dict[str, Any]) -> str:
        payload = json.dumps(context, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def _compact_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": req.get("id"),
            "method": req.get("method"),
            "url": self._truncate(req.get("url") or "", 500),
            "domain": req.get("domain"),
            "path": req.get("path"),
            "headers": req.get("headers") or {},
            "request_body": self._truncate(req.get("request_body") or "", 900),
            "request_body_kind": req.get("request_body_kind"),
            "request_content_type": req.get("request_content_type"),
            "request_body_size": req.get("request_body_size"),
            "request_body_truncated": req.get("request_body_truncated"),
            "response_status": req.get("response_status"),
            "response_headers": req.get("response_headers") or {},
            "response_body": self._truncate(req.get("response_body") or "", 1200),
            "response_body_kind": req.get("response_body_kind"),
            "response_content_type": req.get("response_content_type"),
            "response_body_size": req.get("response_body_size"),
            "response_body_truncated": req.get("response_body_truncated"),
            "response_image_preview_skipped": req.get("response_image_preview_skipped"),
            "response_image_preview_reason": req.get("response_image_preview_reason"),
            "response_time": req.get("response_time"),
            "status": req.get("status"),
            "source": req.get("source"),
            "replayed_from": req.get("replayed_from"),
            "replay_original_url": req.get("replay_original_url"),
            "replay_error": req.get("replay_error"),
        }

    def _is_error(self, req: Dict[str, Any]) -> bool:
        code = req.get("response_status")
        try:
            return code is None or int(code) >= 400 or req.get("status") == "error"
        except (TypeError, ValueError):
            return True

    def _estimate_chars(self, context: Dict[str, Any]) -> int:
        return len(json.dumps(context, ensure_ascii=False))

    def _truncate(self, value: str, limit: int) -> str:
        if len(value) <= limit:
            return value
        return value[:limit] + f"\n...[已截断 {len(value) - limit} 字符]"


ai_context_service = AIContextService()
