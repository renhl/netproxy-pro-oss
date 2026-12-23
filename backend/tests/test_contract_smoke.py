import json
import os
import tempfile
import threading
import unittest
import asyncio
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.main import (
    _as_frontend_dir,
    _frontend_unavailable_response,
    _is_backend_path,
    _resolve_frontend_path,
    app,
)
from app.routers import certificates as certificate_router
from app.routers import proxy_config as proxy_config_router
from app.routers.certificates import _split_host_header
from app.routers.system_proxy import _verify_proxy_port, _verify_proxy_target
from app.config import settings
from app.models.ai_provider import AIProviderConfig  # noqa: F401 - register table
from app.models.ai_test_case import AITestCase
from app.models.database import Base, SessionLocal, engine
from app.models.mock_rule import MockRule
from app.models.request import Request, ensure_request_schema
from app.models.user import User, UserSession, ensure_user_session_schema
from app.services.auth_service import auth_service
from app.services.proxy_service import ProxyService, proxy_service
from app.utils.cert_manager import CertManager
from app.utils import network as network_utils


LOCAL_ORIGIN = {"Origin": "http://127.0.0.1:8090"}


class ContractSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.create_all(bind=engine)
        ensure_request_schema(engine)
        ensure_user_session_schema(engine)
        cls.client = TestClient(app)

    def test_invalid_proxy_restart_does_not_stop_running_service(self) -> None:
        with patch.object(proxy_service, 'stop_proxy') as stop, patch.object(proxy_service, 'start_proxy') as start:
            for endpoint in ('start', 'restart'):
                response = self.client.post(f'/api/proxy/{endpoint}', json={'host': '127.0.0.1', 'port': settings.port})
                self.assertEqual(response.status_code, 400)
            stop.assert_not_called()
            start.assert_not_called()

    def test_proxy_status_reports_effective_listener_not_saved_defaults(self) -> None:
        with patch.object(proxy_service, 'is_running', True), patch.object(proxy_service, 'listen_host', '127.0.0.1'), patch.object(proxy_service, 'listen_port', 9912):
            response = self.client.get('/api/proxy/status')
            self.assertEqual(response.json()['host'], '127.0.0.1')
            self.assertEqual(response.json()['port'], 9912)

    def test_missing_api_route_returns_localized_backend_404(self) -> None:
        response = self.client.get("/api/netproxy-contract-missing")
        self.assertEqual(response.status_code, 404)
        payload = response.json()
        self.assertEqual(payload["detail"], "接口不存在")
        self.assertNotIn("Not Found", response.text)

    def test_auth_disabled_routes_use_local_desktop_user(self) -> None:
        me_response = self.client.get("/api/auth/me")
        self.assertEqual(me_response.status_code, 200)
        me_payload = me_response.json()
        self.assertEqual(me_payload["username"], "local_desktop")
        self.assertEqual(me_payload["display_name"], "本地桌面用户")

        verify_response = self.client.get("/api/auth/verify")
        self.assertEqual(verify_response.status_code, 200)
        verify_payload = verify_response.json()
        self.assertTrue(verify_payload["success"])
        self.assertEqual(verify_payload["user"]["username"], "local_desktop")

        projects_response = self.client.get("/api/projects/")
        self.assertEqual(projects_response.status_code, 200)
        project_names = {project["name"] for project in projects_response.json()}
        self.assertIn("默认项目", project_names)

        logout_without_token = self.client.post("/api/auth/logout")
        self.assertEqual(logout_without_token.status_code, 200)
        self.assertTrue(logout_without_token.json()["success"])

    def test_logout_invalidates_existing_token_when_present(self) -> None:
        marker = uuid4().hex
        username = f"logout_{marker}"
        db = SessionLocal()
        token = None
        try:
            result = asyncio.run(auth_service._local_auth_login(username, "test", db))
            self.assertTrue(result["success"])
            token = result["data"]["token"]
            self.assertIsNotNone(auth_service.verify_token(token, db))

            response = self.client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["success"])

            db.expire_all()
            self.assertIsNone(auth_service.verify_token(token, db))
        finally:
            db.query(User).filter(User.username == username).delete(synchronize_session=False)
            db.commit()
            db.close()

    def test_refresh_rotates_session_tokens(self) -> None:
        marker = uuid4().hex
        username = f"refresh_{marker}"
        db = SessionLocal()
        try:
            result = asyncio.run(auth_service._local_auth_login(username, "test", db))
            self.assertTrue(result["success"])
            old_token = result["data"]["token"]
            old_refresh_token = result["data"]["refresh_token"]
            self.assertIsNotNone(auth_service.verify_token(old_token, db))

            response = self.client.post("/api/auth/refresh", json={"refresh_token": old_refresh_token})
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload["success"])
            new_token = payload["data"]["token"]
            new_refresh_token = payload["data"]["refresh_token"]
            self.assertNotEqual(new_token, old_token)
            self.assertNotEqual(new_refresh_token, old_refresh_token)

            db.expire_all()
            self.assertIsNone(auth_service.verify_token(old_token, db))
            self.assertIsNotNone(auth_service.verify_token(new_token, db))

            stale_response = self.client.post("/api/auth/refresh", json={"refresh_token": old_refresh_token})
            self.assertEqual(stale_response.status_code, 200)
            self.assertFalse(stale_response.json()["success"])
        finally:
            db.query(User).filter(User.username == username).delete(synchronize_session=False)
            db.commit()
            db.close()

    def test_expired_refresh_token_is_rejected(self) -> None:
        marker = uuid4().hex
        username = f"expired_refresh_{marker}"
        db = SessionLocal()
        try:
            result = asyncio.run(auth_service._local_auth_login(username, "test", db))
            self.assertTrue(result["success"])
            refresh_token = result["data"]["refresh_token"]
            refresh_hash = auth_service._hash_token(refresh_token)
            session = db.query(UserSession).filter(UserSession.refresh_token_hash == refresh_hash).first()
            self.assertIsNotNone(session)
            session.refresh_expires_at = datetime.now() - timedelta(seconds=1)
            db.commit()

            response = self.client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertFalse(payload["success"])

            db.expire_all()
            session = db.query(UserSession).filter(UserSession.refresh_token_hash == refresh_hash).first()
            self.assertIsNotNone(session)
            self.assertEqual(session.is_active, 0)
        finally:
            db.query(User).filter(User.username == username).delete(synchronize_session=False)
            db.commit()
            db.close()

    def test_mock_rule_response_status_uses_standard_http_range(self) -> None:
        marker = uuid4().hex
        valid_payload = {
            "name": f"Status Range {marker}",
            "method": "GET",
            "url_pattern": f"https://api.example.test/status-range/{marker}",
            "mock_response_status": 599,
            "mock_response_headers": {"Content-Type": "application/json"},
            "mock_response_body": "{}",
        }
        response = self.client.post("/api/mock/rules", json=valid_payload)
        try:
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            rule_id = payload["id"]
            self.assertEqual(payload["mock_response_status"], 599)

            invalid_create = self.client.post(
                "/api/mock/rules",
                json={**valid_payload, "name": f"Invalid Status {marker}", "mock_response_status": 600},
            )
            self.assertEqual(invalid_create.status_code, 422)
            self.assertEqual(invalid_create.json()["error"], "请求验证失败")
            self.assertIn("输入值必须小于或等于 599", invalid_create.text)
            self.assertNotIn("Input should", invalid_create.text)

            invalid_update = self.client.put(f"/api/mock/rules/{rule_id}", json={"mock_response_status": 600})
            self.assertEqual(invalid_update.status_code, 422)

            invalid_monitor_save = self.client.post(
                "/api/requests/save-to-mock",
                json={
                    "name": f"Invalid Monitor Status {marker}",
                    "method": "GET",
                    "url_pattern": f"https://api.example.test/status-range/manual/{marker}",
                    "response_status": 600,
                },
            )
            self.assertEqual(invalid_monitor_save.status_code, 422)
        finally:
            db = SessionLocal()
            try:
                db.query(MockRule).filter(MockRule.name.contains(marker)).delete(synchronize_session=False)
                db.commit()
            finally:
                db.close()

    def test_system_proxy_current_app_requires_expected_host_and_port(self) -> None:
        self.assertTrue(_verify_proxy_target("127.0.0.1:8889", 8889, "0.0.0.0"))
        self.assertTrue(_verify_proxy_target("localhost:8889", 8889, "127.0.0.1"))
        self.assertTrue(
            _verify_proxy_target(
                "http=127.0.0.1:8889;https=127.0.0.1:8889",
                8889,
                "0.0.0.0",
            )
        )
        self.assertFalse(_verify_proxy_target("10.10.10.10:8889", 8889, "0.0.0.0"))
        self.assertFalse(
            _verify_proxy_target(
                "http=10.10.10.10:8889;https=10.10.10.10:8889",
                8889,
                "127.0.0.1",
            )
        )
        self.assertFalse(
            _verify_proxy_target(
                "http=127.0.0.1:8889;https=10.10.10.10:8889",
                8889,
                "127.0.0.1",
            )
        )
        self.assertFalse(_verify_proxy_target("127.0.0.1:8890", 8889, "127.0.0.1"))

        # Backward-compatible helper intentionally remains port-only for older callers/tests.
        self.assertTrue(_verify_proxy_port("10.10.10.10:8889", 8889))

    def test_request_schema_migration_adds_extra_column_to_existing_history_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sqlite_path = Path(tmp) / "legacy.db"
            migration_engine = create_engine(f"sqlite:///{sqlite_path}")
            try:
                with migration_engine.begin() as connection:
                    connection.execute(text("CREATE TABLE np_requests (id INTEGER PRIMARY KEY, created_at DATETIME)"))

                ensure_request_schema(migration_engine)

                columns = {column["name"] for column in inspect(migration_engine).get_columns("np_requests")}
                self.assertIn("extra", columns)
            finally:
                migration_engine.dispose()

    def test_user_session_schema_migration_adds_refresh_expiry_column(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sqlite_path = Path(tmp) / "legacy-user-session.db"
            migration_engine = create_engine(f"sqlite:///{sqlite_path}")
            try:
                with migration_engine.begin() as connection:
                    connection.execute(text("CREATE TABLE np_user_sessions (id INTEGER PRIMARY KEY)"))

                ensure_user_session_schema(migration_engine)

                columns = {column["name"] for column in inspect(migration_engine).get_columns("np_user_sessions")}
                self.assertIn("refresh_expires_at", columns)
            finally:
                migration_engine.dispose()

    def test_mock_response_cors_allows_head_requests(self) -> None:
        service = ProxyService()
        service._build_response_data = lambda flow: {}  # type: ignore[method-assign]
        service._finalize_response_data = lambda *args, **kwargs: None  # type: ignore[method-assign]

        class FakeHeaders(dict):
            def get(self, key, default=None):
                return super().get(key, default)

        class FakeRequest:
            pretty_url = "https://api.example.test/head"
            headers = FakeHeaders({"Origin": "https://client.example.test"})

        class FakeFlow:
            id = f"cors-head-{uuid4().hex}"
            request = FakeRequest()
            response = None

        flow = FakeFlow()
        service._apply_mock_response(
            flow,  # type: ignore[arg-type]
            {
                "status": 204,
                "headers": {},
                "body": "",
                "delay": 0,
                "rule_id": None,
                "rule_name": "CORS HEAD",
            },
        )

        self.assertIsNotNone(flow.response)
        self.assertEqual(flow.response.status_code, 204)
        self.assertIn("HEAD", flow.response.headers["Access-Control-Allow-Methods"])

    def test_from_curl_endpoint_creates_queryless_rule_and_preserves_request_shape(self) -> None:
        marker = uuid4().hex
        rule_id = None
        response = self.client.post(
            "/api/mock/rules/from-curl",
            json={
                "name": f"Curl Smoke {marker}",
                "description": "curl smoke",
                "curl_command": (
                    "curl --request PATCH --url 'https://api.example.test/v1/profile?debug=1' "
                    "--header='Content-Type: application/json' "
                    "--header 'X-Trace-Id: smoke' "
                    "--data-raw '{\"name\":\"demo\"}'"
                ),
            },
        )
        try:
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            rule_id = payload["id"]
            self.assertEqual(payload["method"], "PATCH")
            self.assertEqual(payload["source"], "curl")
            self.assertEqual(payload["url_pattern"], "https://api.example.test/v1/profile")
            self.assertEqual(payload["mock_request_headers"]["Content-Type"], "application/json")
            self.assertEqual(payload["mock_request_headers"]["X-Trace-Id"], "smoke")
            self.assertEqual(json.loads(payload["mock_request_body"])["name"], "demo")
            self.assertEqual(json.loads(payload["mock_response_body"])["message"], "模拟响应")
            self.assertNotIn("Mock response", payload["mock_response_body"])
        finally:
            if rule_id:
                db = SessionLocal()
                try:
                    db.query(MockRule).filter(MockRule.id == rule_id).delete()
                    db.commit()
                finally:
                    db.close()

    def test_ai_test_cases_list_and_batch_run_report_saved_and_missing_cases(self) -> None:
        marker = uuid4().hex
        case_id = None
        response = self.client.post(
            "/api/ai/test-cases",
            json={
                "cases": [
                    {
                        "name": f"Batch Smoke {marker}",
                        "method": "GET",
                        "url": "127.0.0.1:9/netproxy-batch-smoke",
                        "expected": {"status_code": 200},
                    }
                ],
                "source_type": "smoke",
                "source_id": marker,
                "provider": {"name": "local-smoke"},
            },
            headers=LOCAL_ORIGIN,
        )
        try:
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload["success"])
            self.assertEqual(len(payload["data"]), 1)
            case_id = payload["data"][0]["id"]
            self.assertEqual(payload["data"][0]["url"], "http://127.0.0.1:9/netproxy-batch-smoke")

            list_response = self.client.get(f"/api/ai/test-cases?source_type=smoke&keyword={marker}")
            self.assertEqual(list_response.status_code, 200)
            listed = list_response.json()["data"]
            self.assertEqual([item["id"] for item in listed], [case_id])

            missing_id = 999_999_999
            run_response = self.client.post(
                "/api/ai/test-cases/run-batch",
                json={"ids": [case_id, missing_id], "timeout_seconds": 3},
                headers=LOCAL_ORIGIN,
            )
            self.assertEqual(run_response.status_code, 200)
            run_payload = run_response.json()["data"]
            self.assertEqual(run_payload["summary"]["total"], 2)
            self.assertEqual(run_payload["summary"]["failed"], 2)
            missing = [item for item in run_payload["results"] if item.get("id") == missing_id][0]
            self.assertFalse(missing["success"])
            self.assertEqual(missing["error"], "\u6d4b\u8bd5\u7528\u4f8b\u4e0d\u5b58\u5728")
        finally:
            if case_id:
                db = SessionLocal()
                try:
                    db.query(AITestCase).filter(AITestCase.id == case_id).delete()
                    db.commit()
                finally:
                    db.close()

    def test_live_requests_endpoint_returns_bounded_lightweight_payload(self) -> None:
        marker = f"live-smoke-{uuid4().hex}"
        request_data = {
            "id": marker,
            "method": "POST",
            "url": "https://api.example.test/upload",
            "domain": "api.example.test",
            "path": "/upload",
            "headers": {"Content-Type": "application/octet-stream"},
            "request_body": "x" * 70000,
            "response_status": 200,
            "response_headers": {"Content-Type": "application/json"},
            "response_body": "y" * 70000,
            "response_time": 12,
            "timestamp": 1,
            "status": "completed",
        }
        proxy_service.requests.append(request_data)
        proxy_service.request_index[marker] = request_data
        proxy_service._invalidate_live_payload(marker)
        try:
            response = self.client.get("/api/requests/live?limit=1")
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["total"], 1)
            live_item = payload["requests"][0]
            self.assertEqual(live_item["id"], marker)
            self.assertTrue(live_item["request_body_truncated"])
            self.assertTrue(live_item["response_body_truncated"])
            self.assertLess(len(live_item["request_body"]), len(request_data["request_body"]))
            self.assertLess(len(live_item["response_body"]), len(request_data["response_body"]))

            detail_response = self.client.get(f"/api/requests/{marker}")
            self.assertEqual(detail_response.status_code, 200)
            detail_payload = detail_response.json()
            self.assertEqual(detail_payload["request_body"], request_data["request_body"])
            self.assertEqual(detail_payload["response_body"], request_data["response_body"])
            self.assertFalse(detail_payload["request_body_truncated"])
            self.assertFalse(detail_payload["response_body_truncated"])
        finally:
            proxy_service.requests = [item for item in proxy_service.requests if item.get("id") != marker]
            proxy_service.request_index.pop(marker, None)
            proxy_service.live_payload_cache.pop(marker, None)

    def test_clear_requests_removes_live_and_persisted_history(self) -> None:
        marker = uuid4().hex
        original_live_requests = list(proxy_service.requests)
        original_request_index = dict(proxy_service.request_index)
        original_request_db_ids = dict(proxy_service.request_db_ids)
        original_live_cache = dict(proxy_service.live_payload_cache)

        live_request = {
            "id": f"clear-live-{marker}",
            "method": "GET",
            "url": f"https://api.example.test/clear-live/{marker}",
            "domain": "api.example.test",
            "path": f"/clear-live/{marker}",
            "headers": {},
            "request_body": "",
            "response_status": 200,
            "response_headers": {},
            "response_body": "ok",
            "response_time": 1,
            "timestamp": 1,
            "status": "completed",
        }
        proxy_service.requests.append(live_request)
        proxy_service.request_index[live_request["id"]] = live_request
        proxy_service.request_db_ids[live_request["id"]] = 999_999_999
        proxy_service._invalidate_live_payload(live_request["id"])

        db = SessionLocal()
        request_id = None
        try:
            persisted = Request(
                project_id=1,
                method="GET",
                url=f"https://api.example.test/clear-persisted/{marker}",
                domain="api.example.test",
                path=f"/clear-persisted/{marker}",
                headers={},
                request_body="",
                response_status=200,
                response_headers={},
                response_body="persisted",
                response_time=2,
                status="completed",
            )
            db.add(persisted)
            db.commit()
            request_id = persisted.id
        finally:
            db.close()

        try:
            with patch("app.routers.requests.websocket_manager.broadcast", new_callable=AsyncMock) as broadcast:
                response = self.client.delete("/api/requests/")
            self.assertEqual(response.status_code, 200)
            deleted_count = response.json().get("deleted", 0)
            self.assertGreaterEqual(deleted_count, 1)
            broadcast.assert_awaited_once()
            broadcast_payload = broadcast.await_args.args[0]
            self.assertEqual(broadcast_payload["type"], "requests_cleared")
            self.assertEqual(broadcast_payload["deleted"], deleted_count)
            self.assertTrue(response.json().get("clear_id"))
            self.assertEqual(broadcast_payload["clear_id"], response.json()["clear_id"])

            live_response = self.client.get("/api/requests/live?limit=1000")
            self.assertEqual(live_response.status_code, 200)
            live_ids = {item["id"] for item in live_response.json()["requests"]}
            self.assertNotIn(live_request["id"], live_ids)
            self.assertNotIn(live_request["id"], proxy_service.request_db_ids)

            listing = self.client.get(f"/api/requests/?domain=api.example.test&page_size=500")
            self.assertEqual(listing.status_code, 200)
            self.assertFalse(any(marker in item["url"] for item in listing.json()["requests"]))

            stats = self.client.get("/api/requests/stats/summary")
            self.assertEqual(stats.status_code, 200)
            self.assertEqual(stats.json()["total_requests"], 0)

            if request_id is not None:
                detail = self.client.get(f"/api/requests/{request_id}")
                self.assertEqual(detail.status_code, 404)
        finally:
            proxy_service.requests = original_live_requests
            proxy_service.request_index = original_request_index
            proxy_service.request_db_ids = original_request_db_ids
            proxy_service.live_payload_cache = original_live_cache

    def test_proxy_capture_persists_request_and_response_history(self) -> None:
        marker = uuid4().hex
        service = ProxyService()
        request_id = f"flow-history-{marker}"
        url = f"https://api.example.test/history/{marker}?debug=1"

        class FakeMessage:
            def __init__(self, method: str, pretty_url: str, body: bytes):
                self.method = method
                self.pretty_url = pretty_url
                self.headers = {"Content-Type": "application/json"}
                self.timestamp_start = 100.0
                self._body = body

            def get_content(self, strict: bool = False) -> bytes:
                return self._body

            def get_text(self, strict: bool = False) -> str:
                return self._body.decode("utf-8")

        class FakeFlow:
            def __init__(self):
                self.id = request_id
                self.request = FakeMessage("POST", url, b'{"hello":"history"}')
                self.server_conn = None

        flow = FakeFlow()
        db = SessionLocal()
        try:
            db.query(Request).filter(Request.url.contains(marker)).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()

        try:
            with (
                patch.object(service, "_get_filter_config", return_value={"auto_save_enabled": True}),
                patch.object(service, "_schedule_broadcast"),
                patch.object(service, "_record_to_scenarios"),
                patch.object(service, "_update_scenarios_response"),
            ):
                service._record_request_data(flow, "api.example.test", f"/history/{marker}")

                db = SessionLocal()
                try:
                    persisted = db.query(Request).filter(Request.url.contains(marker)).one()
                    persisted_id = persisted.id
                    self.assertEqual(persisted.method, "POST")
                    self.assertEqual(persisted.request_body, '{"hello":"history"}')
                    self.assertEqual(persisted.status, "pending")
                    self.assertEqual(persisted.extra["request_body_kind"], "text")
                    self.assertEqual(persisted.extra["request_content_type"], "application/json")
                    self.assertEqual(persisted.extra["request_body_size"], len(b'{"hello":"history"}'))
                    self.assertEqual(service.request_index[request_id]["__db_id"], persisted_id)
                    self.assertEqual(service.request_db_ids[request_id], persisted_id)
                finally:
                    db.close()

                service._finalize_response_data(
                    flow,
                    {
                        "id": request_id,
                        "response_status": 201,
                        "response_headers": {"Content-Type": "application/json"},
                        "response_body": '{"ok":true}',
                        "response_time": 0,
                        "status": "completed",
                    },
                )

            db = SessionLocal()
            try:
                updated = db.query(Request).filter(Request.url.contains(marker)).one()
                self.assertEqual(updated.response_status, 201)
                self.assertEqual(updated.response_headers, {"Content-Type": "application/json"})
                self.assertEqual(updated.response_body, '{"ok":true}')
                self.assertEqual(updated.response_time, 0)
                self.assertEqual(updated.status, "completed")
                self.assertNotIn(request_id, service.request_db_ids)

                detail = self.client.get(f"/api/requests/{updated.id}")
                self.assertEqual(detail.status_code, 200)
                detail_payload = detail.json()
                self.assertEqual(detail_payload["response_status"], 201)
                self.assertEqual(detail_payload["response_time"], 0)
                self.assertEqual(detail_payload["request_body_kind"], "text")
                self.assertEqual(detail_payload["request_content_type"], "application/json")
                self.assertEqual(detail_payload["request_body_size"], len(b'{"hello":"history"}'))
            finally:
                db.close()
        finally:
            service.clear_requests()
            db = SessionLocal()
            try:
                db.query(Request).filter(Request.url.contains(marker)).delete(synchronize_session=False)
                db.commit()
            finally:
                db.close()

    def test_proxy_flow_timing_payload_maps_captured_segments(self) -> None:
        service = ProxyService()
        flow = SimpleNamespace(
            request=SimpleNamespace(timestamp_start=100.000, timestamp_end=100.012),
            response=SimpleNamespace(timestamp_start=100.045, timestamp_end=100.071),
            server_conn=SimpleNamespace(
                timestamp_start=99.900,
                timestamp_dns_start=99.910,
                timestamp_dns_end=99.924,
                timestamp_tcp_setup=99.945,
                timestamp_tls_setup=99.954,
            ),
        )

        payload = service._flow_timing_payload(flow)

        self.assertEqual(payload["dns_ms"], 14)
        self.assertEqual(payload["connect_ms"], 21)
        self.assertEqual(payload["tls_ms"], 9)
        self.assertEqual(payload["request_ms"], 12)
        self.assertEqual(payload["wait_ms"], 33)
        self.assertEqual(payload["response_ms"], 26)
        self.assertEqual(payload["timings"], {
            "dns": 14,
            "connect": 21,
            "ssl": 9,
            "send": 12,
            "wait": 33,
            "receive": 26,
        })
        self.assertEqual(payload["server_start_timestamp"], 99.900)
        self.assertEqual(payload["server_tcp_setup_timestamp"], 99.945)
        self.assertEqual(payload["server_tls_setup_timestamp"], 99.954)
        self.assertEqual(payload["dns_start_timestamp"], 99.910)
        self.assertEqual(payload["dns_end_timestamp"], 99.924)
        self.assertEqual(payload["request_start_timestamp"], 100.000)
        self.assertEqual(payload["response_end_timestamp"], 100.071)

    def test_proxy_flow_payload_reads_connection_state_fields(self) -> None:
        service = ProxyService()
        server_state = {
            "address": ("api.example.test", 443),
            "ip_address": ("203.0.113.10", 443),
            "source_address": ("127.0.0.1", 54321),
            "timestamp_start": 200.000,
            "timestamp_tcp_setup": 200.018,
            "timestamp_tls_setup": 200.041,
            "tls_established": True,
            "tls_version": "TLSv1.3",
            "cipher_suite": "TLS_AES_128_GCM_SHA256",
            "alpn": b"h2",
            "sni": "api.example.test",
        }
        flow = SimpleNamespace(
            request=SimpleNamespace(timestamp_start=200.050, timestamp_end=200.061),
            response=SimpleNamespace(timestamp_start=200.120, timestamp_end=200.155),
            client_conn=SimpleNamespace(address=("127.0.0.1", 61234)),
            server_conn=SimpleNamespace(get_state=lambda: server_state),
        )

        timing_payload = service._flow_timing_payload(flow)
        connection_payload = service._flow_connection_payload(flow)

        self.assertEqual(timing_payload["connect_ms"], 18)
        self.assertEqual(timing_payload["tls_ms"], 23)
        self.assertEqual(timing_payload["request_ms"], 11)
        self.assertEqual(timing_payload["wait_ms"], 59)
        self.assertEqual(timing_payload["response_ms"], 35)
        self.assertEqual(timing_payload["server_start_timestamp"], 200.000)
        self.assertEqual(timing_payload["server_tcp_setup_timestamp"], 200.018)
        self.assertEqual(timing_payload["server_tls_setup_timestamp"], 200.041)
        self.assertNotIn("dns_ms", timing_payload)
        self.assertEqual(connection_payload["resolved_ip"], "203.0.113.10")
        self.assertEqual(connection_payload["server_address"], "api.example.test:443")
        self.assertEqual(connection_payload["remote_address"], "203.0.113.10:443")
        self.assertEqual(connection_payload["source_address"], "127.0.0.1:54321")
        self.assertEqual(connection_payload["client_ip"], "127.0.0.1")
        self.assertEqual(connection_payload["client_address"], "127.0.0.1:61234")
        self.assertEqual(connection_payload["client_addr"], "127.0.0.1:61234")
        self.assertEqual(connection_payload["tls_version"], "TLSv1.3")
        self.assertEqual(connection_payload["cipher_suite"], "TLS_AES_128_GCM_SHA256")
        self.assertEqual(connection_payload["alpn"], "h2")
        self.assertEqual(connection_payload["sni"], "api.example.test")

    def test_proxy_flow_timing_payload_uses_connection_hook_cache(self) -> None:
        service = ProxyService()
        server = SimpleNamespace(id="server-cache-1", address=("api.example.test", 443))
        hook_data = SimpleNamespace(server=server, client=SimpleNamespace())

        with patch("app.services.proxy_service.time.time", return_value=500.000):
            service.server_connect(hook_data)
        with patch("app.services.proxy_service.time.time", return_value=500.042):
            service.server_connected(hook_data)

        flow = SimpleNamespace(
            request=SimpleNamespace(timestamp_start=500.100, timestamp_end=500.114),
            response=SimpleNamespace(timestamp_start=500.150, timestamp_end=500.190),
            server_conn=SimpleNamespace(id="server-cache-1"),
        )

        payload = service._flow_timing_payload(flow)

        self.assertEqual(payload["server_start_timestamp"], 500.000)
        self.assertEqual(payload["server_tcp_setup_timestamp"], 500.042)
        self.assertEqual(payload["connect_ms"], 42)
        self.assertEqual(payload["request_ms"], 14)
        self.assertEqual(payload["wait_ms"], 36)
        self.assertEqual(payload["response_ms"], 40)
        self.assertEqual(payload["timings"]["connect"], 42)

    def test_proxy_flow_timing_payload_reads_alias_fields_and_zero_timestamps(self) -> None:
        service = ProxyService()
        flow = SimpleNamespace(
            request=SimpleNamespace(get_state=lambda: {
                "request_start_timestamp": 0.000,
                "request_end_timestamp": 0.005,
            }),
            response=SimpleNamespace(get_state=lambda: {
                "response_start_timestamp": 0.020,
                "response_end_timestamp": 0.030,
            }),
            server_conn=SimpleNamespace(get_state=lambda: {
                "server_start_timestamp": 0.000,
                "connect_end_timestamp": 0.010,
                "ssl_setup_timestamp": 0.015,
            }),
        )

        payload = service._flow_timing_payload(flow)

        self.assertEqual(payload["connect_ms"], 10)
        self.assertEqual(payload["tls_ms"], 5)
        self.assertEqual(payload["request_ms"], 5)
        self.assertEqual(payload["wait_ms"], 15)
        self.assertEqual(payload["response_ms"], 10)
        self.assertEqual(payload["server_start_timestamp"], 0.000)
        self.assertEqual(payload["request_start_timestamp"], 0.000)
        self.assertEqual(payload["response_end_timestamp"], 0.030)

    def test_proxy_flow_timing_payload_reads_nested_timing_containers(self) -> None:
        service = ProxyService()
        flow = SimpleNamespace(
            request=SimpleNamespace(get_state=lambda: {
                "time_info": {
                    "request_start": 400.100,
                    "request_end": 400.112,
                },
            }),
            response=SimpleNamespace(get_state=lambda: {
                "timings": {
                    "responseStart": 400.151,
                    "responseEnd": 400.184,
                },
            }),
            server_conn=SimpleNamespace(get_state=lambda: {
                "timing": {
                    "serverStart": 400.000,
                    "dnsStart": 400.004,
                    "dnsEnd": 400.012,
                    "tcpSetup": 400.035,
                    "tlsSetup": 400.061,
                },
            }),
        )

        payload = service._flow_timing_payload(flow)

        self.assertEqual(payload["dns_ms"], 8)
        self.assertEqual(payload["connect_ms"], 23)
        self.assertEqual(payload["tls_ms"], 26)
        self.assertEqual(payload["request_ms"], 12)
        self.assertEqual(payload["wait_ms"], 39)
        self.assertEqual(payload["response_ms"], 33)
        self.assertEqual(payload["timings"], {
            "dns": 8,
            "connect": 23,
            "ssl": 26,
            "send": 12,
            "wait": 39,
            "receive": 33,
        })

    def test_proxy_flow_timing_payload_falls_back_to_total_wait_segment(self) -> None:
        service = ProxyService()
        flow = SimpleNamespace(
            request=SimpleNamespace(timestamp_start=300.000, timestamp_end=None),
            response=SimpleNamespace(timestamp_start=None, timestamp_end=300.074),
            server_conn=SimpleNamespace(),
        )

        payload = service._flow_timing_payload(flow)

        self.assertEqual(payload["wait_ms"], 74)
        self.assertEqual(payload["timings"], {"wait": 74})
        self.assertEqual(payload["request_start_timestamp"], 300.000)
        self.assertEqual(payload["response_end_timestamp"], 300.074)
        self.assertNotIn("request_ms", payload)
        self.assertNotIn("response_ms", payload)

    def test_persisted_request_status_and_zero_duration_are_preserved(self) -> None:
        marker = uuid4().hex
        db = SessionLocal()
        request_ids = []
        try:
            not_found = Request(
                project_id=1,
                method="GET",
                url=f"https://api.example.test/status/{marker}/not-found",
                domain="api.example.test",
                path=f"/status/{marker}/not-found",
                headers={},
                request_body="",
                response_status=404,
                response_headers={"Content-Type": "text/plain"},
                response_body="missing",
                response_time=0,
                status="completed",
            )
            no_content = Request(
                project_id=1,
                method="DELETE",
                url=f"https://api.example.test/status/{marker}/no-content",
                domain="api.example.test",
                path=f"/status/{marker}/no-content",
                headers={},
                request_body="",
                response_status=204,
                response_headers={},
                response_body="",
                response_time=0,
                status="pending",
            )
            network_error = Request(
                project_id=1,
                method="POST",
                url=f"https://api.example.test/status/{marker}/network-error",
                domain="api.example.test",
                path=f"/status/{marker}/network-error",
                headers={},
                request_body="",
                response_status=None,
                response_headers={},
                response_body="Connection refused",
                response_time=3,
                status="error",
                extra={"source": "replay", "replay_error": "Connection refused"},
            )
            db.add_all([not_found, no_content, network_error])
            db.commit()
            request_ids = [not_found.id, no_content.id, network_error.id]

            detail = self.client.get(f"/api/requests/{not_found.id}")
            self.assertEqual(detail.status_code, 200)
            detail_payload = detail.json()
            self.assertEqual(detail_payload["status"], "error")
            self.assertEqual(detail_payload["response_status"], 404)
            self.assertEqual(detail_payload["response_time"], 0)

            network_detail = self.client.get(f"/api/requests/{network_error.id}")
            self.assertEqual(network_detail.status_code, 200)
            network_payload = network_detail.json()
            self.assertEqual(network_payload["status"], "error")
            self.assertIsNone(network_payload["response_status"])
            self.assertEqual(network_payload["source"], "replay")
            self.assertEqual(network_payload["replay_error"], "Connection refused")

            listing = self.client.get(f"/api/requests/?domain=api.example.test&page_size=500")
            self.assertEqual(listing.status_code, 200)
            rows = {
                item["id"]: item
                for item in listing.json()["requests"]
                if marker in item["url"]
            }
            self.assertEqual(rows[str(not_found.id)]["status"], "error")
            self.assertEqual(rows[str(no_content.id)]["status"], "completed")
            self.assertEqual(rows[str(no_content.id)]["response_status"], 204)
            self.assertEqual(rows[str(no_content.id)]["response_time"], 0)
            self.assertEqual(rows[str(network_error.id)]["status"], "error")
            self.assertIsNone(rows[str(network_error.id)]["response_status"])
            self.assertEqual(rows[str(network_error.id)]["source"], "replay")
            self.assertEqual(rows[str(network_error.id)]["replay_error"], "Connection refused")

            stats = self.client.get("/api/requests/stats/summary")
            self.assertEqual(stats.status_code, 200)
            self.assertGreaterEqual(stats.json()["error_requests"], 2)
        finally:
            if request_ids:
                db.query(Request).filter(Request.id.in_(request_ids)).delete(synchronize_session=False)
                db.commit()
            db.close()

    @patch.object(proxy_service, "_get_filter_config", return_value={"auto_save_enabled": True})
    def test_replay_endpoint_sends_request_and_records_live_result(self, _filter_config) -> None:
        class ReplayHandler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
                self.server.seen_request = {  # type: ignore[attr-defined]
                    "method": self.command,
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": body,
                }
                response_body = json.dumps({"ok": True, "path": self.path}).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Replay-Response", "recorded")
                self.send_header("Content-Length", str(len(response_body)))
                self.end_headers()
                self.wfile.write(response_body)

            def do_PUT(self) -> None:
                self.do_POST()

            def log_message(self, format: str, *args) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), ReplayHandler)
        server.seen_request = None  # type: ignore[attr-defined]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        marker = f"replay-source-{uuid4().hex}"
        replay_ids = []
        request_data = {
            "id": marker,
            "method": "POST",
            "url": f"http://127.0.0.1:{server.server_port}/repeat-smoke/{marker}?x=1",
            "domain": "127.0.0.1",
            "path": f"/repeat-smoke/{marker}",
            "headers": {
                "Content-Type": "application/json",
                "Host": "original.example",
                "Connection": "close",
                "X-Replay-Smoke": "yes",
            },
            "request_body": "{\"hello\":\"repeat\"}",
            "timestamp": 1,
            "status": "completed",
        }
        proxy_service.requests.append(request_data)
        proxy_service.request_index[marker] = request_data
        proxy_service._invalidate_live_payload(marker)
        try:
            response = self.client.post(f"/api/requests/{marker}/replay", json={"timeout_seconds": 5})
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload["success"])
            live_request = payload["request"]
            replay_ids.append(live_request["id"])
            replay_id = replay_ids[-1]
            self.assertNotEqual(replay_id, marker)
            self.assertEqual(live_request["source"], "replay")
            self.assertEqual(live_request["replayed_from"], marker)
            self.assertEqual(live_request["response_status"], 201)
            self.assertEqual(live_request["response_headers"]["x-replay-response"], "recorded")
            self.assertIn("\"ok\": true", live_request["response_body"])
            self.assertIn(replay_id, proxy_service.request_index)

            seen = server.seen_request  # type: ignore[attr-defined]
            self.assertIsNotNone(seen)
            self.assertEqual(seen["path"], f"/repeat-smoke/{marker}?x=1")
            self.assertEqual(seen["headers"]["X-Replay-Smoke"], "yes")
            self.assertEqual(seen["headers"]["Host"], f"127.0.0.1:{server.server_port}")
            self.assertEqual(seen["body"], b"{\"hello\":\"repeat\"}")

            edited_url = f"http://127.0.0.1:{server.server_port}/edited-repeat/{marker}?y=2"
            edited_response = self.client.post(
                f"/api/requests/{marker}/replay",
                json={
                    "timeout_seconds": 5,
                    "method": "PUT",
                    "url": edited_url,
                    "headers": {
                        "Host": "ignored.example",
                        "Content-Type": "application/json",
                        "X-Edited-Replay": "yes",
                    },
                    "request_body": {"edited": True},
                },
            )
            self.assertEqual(edited_response.status_code, 200)
            edited_live_request = edited_response.json()["request"]
            replay_ids.append(edited_live_request["id"])
            self.assertEqual(edited_live_request["method"], "PUT")
            self.assertEqual(edited_live_request["url"], edited_url)
            self.assertEqual(edited_live_request["replay_original_url"], request_data["url"])
            self.assertEqual(edited_live_request["path"], f"/edited-repeat/{marker}")
            self.assertEqual(edited_live_request["headers"]["X-Edited-Replay"], "yes")
            self.assertNotIn("Host", edited_live_request["headers"])

            seen = server.seen_request  # type: ignore[attr-defined]
            self.assertEqual(seen["method"], "PUT")
            self.assertEqual(seen["path"], f"/edited-repeat/{marker}?y=2")
            self.assertEqual(seen["headers"]["Host"], f"127.0.0.1:{server.server_port}")
            self.assertEqual(seen["headers"]["X-Edited-Replay"], "yes")
            self.assertEqual(seen["body"], b"{\"edited\": true}")

            listing = self.client.get(f"/api/requests/?domain=127.0.0.1&page_size=500")
            self.assertEqual(listing.status_code, 200)
            persisted = [item for item in listing.json()["requests"] if marker in item["url"]]
            self.assertEqual(len(persisted), 2)
            self.assertEqual({item["response_status"] for item in persisted}, {201})
            self.assertTrue(all(item["status"] == "completed" for item in persisted))
            self.assertEqual({item["source"] for item in persisted}, {"replay"})
            self.assertEqual({item["replayed_from"] for item in persisted}, {marker})
            self.assertEqual({item["replay_original_url"] for item in persisted}, {request_data["url"]})

            detail = self.client.get(f"/api/requests/{persisted[0]['id']}")
            self.assertEqual(detail.status_code, 200)
            detail_payload = detail.json()
            self.assertIn(marker, detail_payload["url"])
            self.assertEqual(detail_payload["source"], "replay")
            self.assertEqual(detail_payload["replayed_from"], marker)
            self.assertEqual(detail_payload["replay_original_url"], request_data["url"])
        finally:
            server.shutdown()
            thread.join(timeout=2)
            server.server_close()
            remove_ids = {marker}
            remove_ids.update(replay_ids)
            proxy_service.requests = [item for item in proxy_service.requests if item.get("id") not in remove_ids]
            for request_id in remove_ids:
                proxy_service.request_index.pop(request_id, None)
                proxy_service.request_db_ids.pop(request_id, None)
                proxy_service.live_payload_cache.pop(request_id, None)
                proxy_service.image_previews.pop(request_id, None)
            db = SessionLocal()
            try:
                db.query(Request).filter(Request.url.contains(marker)).delete(synchronize_session=False)
                db.commit()
            finally:
                db.close()

    @patch.object(proxy_service, "_get_filter_config", return_value={"auto_save_enabled": True})
    def test_compose_endpoint_sends_manual_request_and_records_live_result(self, _filter_config) -> None:
        class ComposeHandler(BaseHTTPRequestHandler):
            def do_PATCH(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
                self.server.seen_request = {  # type: ignore[attr-defined]
                    "method": self.command,
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": body,
                }
                response_body = json.dumps({"composed": True, "path": self.path}).encode("utf-8")
                self.send_response(202)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Compose-Response", "recorded")
                self.send_header("Content-Length", str(len(response_body)))
                self.end_headers()
                self.wfile.write(response_body)

            def log_message(self, format: str, *args) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), ComposeHandler)
        server.seen_request = None  # type: ignore[attr-defined]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        compose_id = None
        marker = uuid4().hex
        compose_url = f"http://127.0.0.1:{server.server_port}/compose-smoke/{marker}?from=manual"
        try:
            response = self.client.post(
                "/api/requests/compose",
                json={
                    "timeout_seconds": 5,
                    "method": "PATCH",
                    "url": compose_url,
                    "headers": {
                        "Host": "ignored.example",
                        "Connection": "close",
                        "Content-Type": "application/json",
                        "X-Compose-Smoke": "yes",
                    },
                    "request_body": {"hello": "compose"},
                },
            )
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload["success"])
            live_request = payload["request"]
            compose_id = live_request["id"]
            self.assertTrue(compose_id.startswith("compose-"))
            self.assertEqual(live_request["source"], "compose")
            self.assertEqual(live_request["method"], "PATCH")
            self.assertEqual(live_request["url"], compose_url)
            self.assertEqual(live_request["path"], f"/compose-smoke/{marker}")
            self.assertEqual(live_request["headers"]["X-Compose-Smoke"], "yes")
            self.assertNotIn("Host", live_request["headers"])
            self.assertEqual(live_request["response_status"], 202)
            self.assertEqual(live_request["response_headers"]["x-compose-response"], "recorded")
            self.assertIn("\"composed\": true", live_request["response_body"])
            self.assertIn(compose_id, proxy_service.request_index)

            seen = server.seen_request  # type: ignore[attr-defined]
            self.assertIsNotNone(seen)
            self.assertEqual(seen["method"], "PATCH")
            self.assertEqual(seen["path"], f"/compose-smoke/{marker}?from=manual")
            self.assertEqual(seen["headers"]["Host"], f"127.0.0.1:{server.server_port}")
            self.assertEqual(seen["headers"]["X-Compose-Smoke"], "yes")
            self.assertEqual(seen["body"], b"{\"hello\": \"compose\"}")

            listing = self.client.get(f"/api/requests/?domain=127.0.0.1&page_size=500")
            self.assertEqual(listing.status_code, 200)
            persisted = [item for item in listing.json()["requests"] if marker in item["url"]]
            self.assertEqual(len(persisted), 1)
            self.assertEqual(persisted[0]["response_status"], 202)
            self.assertEqual(persisted[0]["status"], "completed")
            self.assertEqual(persisted[0]["source"], "compose")

            detail = self.client.get(f"/api/requests/{persisted[0]['id']}")
            self.assertEqual(detail.status_code, 200)
            detail_payload = detail.json()
            self.assertEqual(detail_payload["source"], "compose")
            self.assertEqual(detail_payload["response_headers"]["x-compose-response"], "recorded")
        finally:
            server.shutdown()
            thread.join(timeout=2)
            server.server_close()
            if compose_id:
                proxy_service.requests = [item for item in proxy_service.requests if item.get("id") != compose_id]
                proxy_service.request_index.pop(compose_id, None)
                proxy_service.request_db_ids.pop(compose_id, None)
                proxy_service.live_payload_cache.pop(compose_id, None)
                proxy_service.image_previews.pop(compose_id, None)
            db = SessionLocal()
            try:
                db.query(Request).filter(Request.url.contains(marker)).delete(synchronize_session=False)
                db.commit()
            finally:
                db.close()

    def test_synthetic_request_endpoints_reject_unknown_methods(self) -> None:
        compose_response = self.client.post(
            "/api/requests/compose",
            json={
                "method": "TRACE",
                "url": "http://127.0.0.1:1/invalid-method",
            },
        )
        self.assertEqual(compose_response.status_code, 422)
        self.assertIn("HTTP 方法必须是", compose_response.text)
        self.assertNotIn("Value error", compose_response.text)
        self.assertIn("HTTP 方法必须是", compose_response.json()["detail"][0]["ctx"]["error"])

        replay_response = self.client.post(
            "/api/requests/not-found/replay",
            json={"method": "TRACE"},
        )
        self.assertEqual(replay_response.status_code, 422)
        self.assertIn("HTTP 方法必须是", replay_response.text)
        self.assertNotIn("Value error", replay_response.text)

    def test_image_preview_payload_caches_bytes_and_exposes_metadata(self) -> None:
        class ImageMessage:
            headers = {"Content-Type": "image/png; charset=binary"}

            def __init__(self, content: bytes) -> None:
                self.raw_content = content

            def get_content(self, strict: bool = True):
                return self.raw_content

        service = ProxyService()
        content = b"\x89PNG\r\n\x1a\nsmoke"
        payload = service._image_preview_payload(ImageMessage(content), "image-smoke")

        self.assertEqual(payload["response_body_kind"], "image")
        self.assertEqual(payload["response_content_type"], "image/png")
        self.assertEqual(payload["response_body_size"], len(content))
        self.assertEqual(payload["response_image_preview_url"], "/api/requests/live/image-smoke/image-preview")
        self.assertEqual(service.get_image_preview("image-smoke")["content"], content)

    def test_binary_response_payload_omits_inline_text(self) -> None:
        class BinaryMessage:
            headers = {"Content-Type": "application/octet-stream"}

            def __init__(self, content: bytes) -> None:
                self.raw_content = content

            def get_content(self, strict: bool = True):
                return self.raw_content

        service = ProxyService()
        content = b"\x00\x01\x02\x03binary-payload"
        payload = service._binary_response_payload(BinaryMessage(content), "binary-smoke")

        self.assertIsNotNone(payload)
        self.assertEqual(payload["response_body_kind"], "binary")
        self.assertEqual(payload["response_content_type"], "application/octet-stream")
        self.assertEqual(payload["response_body_size"], len(content))
        self.assertEqual(payload["response_body"], f"[二进制响应：application/octet-stream, {len(content)} bytes]")

    def test_text_like_response_payload_is_not_marked_binary(self) -> None:
        class JsonMessage:
            headers = {"Content-Type": "application/json; charset=utf-8"}

            def get_content(self, strict: bool = True):
                return b'{"ok": true}'

        service = ProxyService()
        self.assertIsNone(service._binary_response_payload(JsonMessage(), "json-smoke"))

    def test_binary_request_payload_omits_inline_text(self) -> None:
        class BinaryRequestMessage:
            headers = {"Content-Type": "application/octet-stream"}

            def get_content(self, strict: bool = True):
                return b"\x00\x01\x02upload-bytes"

        service = ProxyService()
        payload = service._request_body_payload(BinaryRequestMessage())

        self.assertEqual(payload["request_body_kind"], "binary")
        self.assertEqual(payload["request_content_type"], "application/octet-stream")
        self.assertEqual(payload["request_body_size"], 15)
        self.assertEqual(payload["request_body"], "[二进制请求：application/octet-stream, 15 bytes]")

    def test_replay_rejects_captured_binary_request_body_without_override(self) -> None:
        request_id = f"binary-replay-{uuid4().hex}"
        request_data = {
            "id": request_id,
            "method": "POST",
            "url": "https://api.example.test/upload",
            "domain": "api.example.test",
            "path": "/upload",
            "headers": {"Content-Type": "application/octet-stream"},
            "request_body": "[二进制请求：application/octet-stream, 15 bytes]",
            "request_body_kind": "binary",
            "request_content_type": "application/octet-stream",
            "request_body_size": 15,
            "timestamp": 1,
            "status": "completed",
        }
        proxy_service.requests.append(request_data)
        proxy_service.request_index[request_id] = request_data
        try:
            response = self.client.post(f"/api/requests/{request_id}/replay", json={"timeout_seconds": 3})
            self.assertEqual(response.status_code, 400)
            self.assertIn("二进制请求体需要显式覆盖 request_body 后才能重放", response.text)
        finally:
            proxy_service.requests = [item for item in proxy_service.requests if item.get("id") != request_id]
            proxy_service.request_index.pop(request_id, None)
            proxy_service.live_payload_cache.pop(request_id, None)

    def test_proxy_stop_clears_handles_only_after_thread_exits(self) -> None:
        class FakeMaster:
            def __init__(self) -> None:
                self.shutdown_called = False

            def shutdown(self) -> None:
                self.shutdown_called = True

        class FakeThread:
            def __init__(self) -> None:
                self.alive = True
                self.join_timeout = None

            def is_alive(self) -> bool:
                return self.alive

            def join(self, timeout=None) -> None:
                self.join_timeout = timeout
                self.alive = False

        service = ProxyService()
        master = FakeMaster()
        thread = FakeThread()
        service.master = master
        service.proxy_thread = thread
        service.is_running = True
        service.listen_host = "0.0.0.0"
        service.listen_port = 8889

        service.stop_proxy()

        self.assertTrue(master.shutdown_called)
        self.assertEqual(thread.join_timeout, 5)
        self.assertIsNone(service.master)
        self.assertIsNone(service.proxy_thread)
        self.assertFalse(service.is_running)

    def test_proxy_stop_timeout_keeps_shutdown_handle(self) -> None:
        class FakeMaster:
            def __init__(self) -> None:
                self.shutdown_called = False

            def shutdown(self) -> None:
                self.shutdown_called = True

        class StuckThread:
            def is_alive(self) -> bool:
                return True

            def join(self, timeout=None) -> None:
                return None

        service = ProxyService()
        master = FakeMaster()
        thread = StuckThread()
        service.master = master
        service.proxy_thread = thread
        service.is_running = True

        with self.assertRaises(RuntimeError):
            service.stop_proxy()

        self.assertTrue(master.shutdown_called)
        self.assertIs(service.master, master)
        self.assertIs(service.proxy_thread, thread)
        self.assertTrue(service.is_running)

    def test_packaged_frontend_does_not_swallow_backend_or_internal_paths(self) -> None:
        self.assertTrue(_is_backend_path("api/ai/providers"))
        self.assertTrue(_is_backend_path("api/requests/live"))
        self.assertTrue(_is_backend_path("ws/status"))
        self.assertTrue(_is_backend_path("openapi.json"))
        self.assertTrue(_is_backend_path("mitm.it"))
        self.assertFalse(_is_backend_path("ai-test-cases"))
        self.assertFalse(_is_backend_path("settings"))

        original = os.environ.get("FRONTEND_DIST")
        with tempfile.TemporaryDirectory() as tmp:
            frontend_dir = Path(tmp)
            index_file = frontend_dir / "index.html"
            index_file.write_text("<!doctype html><title>NetProxy Pro</title>", encoding="utf-8")

            self.assertEqual(_as_frontend_dir(frontend_dir), frontend_dir)
            self.assertEqual(_as_frontend_dir(index_file), frontend_dir)
            (frontend_dir / "package.json").write_text("{}", encoding="utf-8")
            self.assertIsNone(_as_frontend_dir(frontend_dir))

            (frontend_dir / "package.json").unlink()
            os.environ["FRONTEND_DIST"] = str(index_file)
            self.assertEqual(_resolve_frontend_path(), frontend_dir.resolve())

        if original is None:
            os.environ.pop("FRONTEND_DIST", None)
        else:
            os.environ["FRONTEND_DIST"] = original

    def test_electron_packaged_frontend_layout_is_detected(self) -> None:
        original_env = os.environ.get("FRONTEND_DIST")
        original_cwd = Path.cwd()
        try:
            os.environ.pop("FRONTEND_DIST", None)
            with tempfile.TemporaryDirectory() as tmp:
                resources_dir = Path(tmp) / "resources"
                backend_dir = resources_dir / "backend"
                frontend_dir = resources_dir / "frontend"
                backend_dir.mkdir(parents=True)
                frontend_dir.mkdir(parents=True)
                (frontend_dir / "index.html").write_text("<!doctype html><title>Electron</title>", encoding="utf-8")

                try:
                    os.chdir(backend_dir)
                    self.assertEqual(_resolve_frontend_path(), frontend_dir.resolve())
                finally:
                    os.chdir(original_cwd)
        finally:
            os.chdir(original_cwd)
            if original_env is None:
                os.environ.pop("FRONTEND_DIST", None)
            else:
                os.environ["FRONTEND_DIST"] = original_env

    def test_development_frontend_dist_is_preferred_over_source_template(self) -> None:
        original_env = os.environ.get("FRONTEND_DIST")
        original_cwd = Path.cwd()
        try:
            os.environ.pop("FRONTEND_DIST", None)
            with tempfile.TemporaryDirectory() as tmp:
                workspace_dir = Path(tmp) / "workspace"
                backend_dir = workspace_dir / "backend"
                source_frontend_dir = workspace_dir / "frontend"
                dist_frontend_dir = source_frontend_dir / "dist"
                backend_dir.mkdir(parents=True)
                source_frontend_dir.mkdir(parents=True)
                dist_frontend_dir.mkdir(parents=True)
                (source_frontend_dir / "index.html").write_text("<!doctype html><title>Source</title>", encoding="utf-8")
                (source_frontend_dir / "package.json").write_text("{}", encoding="utf-8")
                (dist_frontend_dir / "index.html").write_text("<!doctype html><title>Dist</title>", encoding="utf-8")

                try:
                    os.chdir(backend_dir)
                    self.assertEqual(_resolve_frontend_path(), dist_frontend_dir.resolve())
                    (dist_frontend_dir / "index.html").unlink()
                    self.assertNotEqual(_resolve_frontend_path(), source_frontend_dir.resolve())
                finally:
                    os.chdir(original_cwd)
        finally:
            os.chdir(original_cwd)
            if original_env is None:
                os.environ.pop("FRONTEND_DIST", None)
            else:
                os.environ["FRONTEND_DIST"] = original_env

    def test_frontend_unavailable_response_is_stable_when_index_disappears(self) -> None:
        response = _frontend_unavailable_response(Path("/tmp/netproxy-missing-dist"))
        self.assertEqual(response.status_code, 503)
        body = response.body.decode("utf-8")
        self.assertIn("前端页面正在构建或暂不可用", body)
        self.assertIn("/health", body)

    def test_certificate_generation_does_not_require_proxy_port(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_manager = CertManager(tmp)
            for cert_file in Path(tmp).glob("mitmproxy-*"):
                cert_file.unlink()

            self.assertTrue(cert_manager.generate_ca_certificate())
            self.assertTrue((Path(tmp) / "mitmproxy-ca.pem").is_file())
            self.assertTrue((Path(tmp) / "mitmproxy-ca-cert.pem").is_file())

    def test_mitm_certificate_page_preserves_request_port(self) -> None:
        self.assertEqual(_split_host_header("localhost:8123"), ("localhost", 8123))
        self.assertEqual(_split_host_header("127.0.0.1:9001"), ("127.0.0.1", 9001))
        self.assertEqual(_split_host_header("[::1]:9002"), ("::1", 9002))

        response = self.client.get("/api/cert/mitm.it", headers={"host": "localhost:8123"})
        self.assertEqual(response.status_code, 200)
        body = response.text
        self.assertIn(":8123/api/cert/download/cer", body)
        self.assertNotIn(":8090/api/cert/download/cer", body)

    def test_certificate_info_uses_request_host_and_lan_address(self) -> None:
        with patch.object(certificate_router, "_discover_local_ipv4_for_cert_page", return_value="192.168.1.50"):
            response = self.client.get("/api/cert/info", headers={"host": "localhost:8123"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        data = payload["data"]
        self.assertEqual(data["download_urls"]["cer"], "http://192.168.1.50:8123/api/cert/download/cer")
        self.assertEqual(data["download_urls"]["certificate_page"], "http://192.168.1.50:8123/api/cert/mitm.it")
        self.assertEqual(data["mobile_access"]["proxy_address"], "192.168.1.50:8889")
        self.assertEqual(data["mobile_access"]["certificate_url"], "http://192.168.1.50:8123/api/cert/mitm.it")
        self.assertTrue(data["mobile_access"]["lan_ip_available"])

    def test_certificate_lan_ip_discovery_falls_back_to_hostname(self) -> None:
        class FailingSocket:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def connect(self, *_args):
                raise OSError("offline route")

        fake_infos = [
            (None, None, None, None, ("127.0.0.1", 0)),
            (None, None, None, None, ("169.254.1.10", 0)),
            (None, None, None, None, ("192.168.1.66", 0)),
        ]

        with patch.object(network_utils.socket, "socket", return_value=FailingSocket()), \
            patch.object(network_utils.socket, "gethostname", return_value="netproxy.local"), \
            patch.object(network_utils.socket, "getaddrinfo", return_value=fake_infos):
            self.assertEqual(certificate_router._discover_local_ipv4_for_cert_page(), "192.168.1.66")

    def test_lan_ip_helper_rejects_unusable_mobile_proxy_addresses(self) -> None:
        for address in ("192.168.1.66", "10.0.0.2", "172.16.0.3"):
            self.assertTrue(network_utils.is_usable_lan_ipv4(address))
        for address in (
            "",
            "localhost",
            "127.0.0.1",
            "0.0.0.0",
            "169.254.1.10",
            "224.0.0.1",
            "240.0.0.1",
            "255.255.255.255",
            "::1",
        ):
            self.assertFalse(network_utils.is_usable_lan_ipv4(address))

    def test_local_ip_endpoint_marks_mobile_proxy_accessibility(self) -> None:
        original_host = settings.proxy_host
        original_port = settings.proxy_port
        try:
            settings.proxy_host = "0.0.0.0"
            settings.proxy_port = 8899
            with patch.object(proxy_config_router, "_discover_local_ip", return_value="192.168.1.60"):
                lan_response = self.client.get("/api/proxy/local-ip")
            lan_payload = lan_response.json()["data"]
            self.assertTrue(lan_payload["lan_accessible"])
            self.assertEqual(lan_payload["proxy_address"], "192.168.1.60:8899")
            self.assertEqual(lan_payload["mobile_proxy_address"], "192.168.1.60:8899")
            self.assertEqual(lan_payload["local_proxy_address"], "127.0.0.1:8899")

            settings.proxy_host = "LOCALHOST"
            with patch.object(proxy_config_router, "_discover_local_ip", return_value="192.168.1.60"):
                local_response = self.client.get("/api/proxy/local-ip")
            local_payload = local_response.json()["data"]
            self.assertFalse(local_payload["lan_accessible"])
            self.assertEqual(local_payload["proxy_address"], "127.0.0.1:8899")
            self.assertEqual(local_payload["proxy_bind_host"], "localhost")
            self.assertEqual(local_payload["mobile_proxy_address"], "")
            self.assertIn("手机无法连接", local_payload["lan_warning"])
        finally:
            settings.proxy_host = original_host
            settings.proxy_port = original_port

    def test_certificate_installer_opens_macos_system_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_path = Path(tmp) / "NetProxy-Pro-CA.cer"
            cert_path.write_text("fake cert", encoding="utf-8")

            with patch.object(certificate_router.platform, "system", return_value="Darwin"), \
                patch.object(certificate_router, "_write_friendly_certificate", return_value=cert_path), \
                patch.object(certificate_router.subprocess, "Popen") as popen:
                response = self.client.post("/api/cert/open-installer")

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload["success"])
            self.assertEqual(payload["data"]["platform"], "macOS")
            self.assertEqual(payload["data"]["installer"], "钥匙串访问")
            self.assertTrue(payload["data"]["requires_user_approval"])
            popen.assert_called_once()
            self.assertEqual(popen.call_args.args[0], ["open", str(cert_path)])

    def test_certificate_installer_opens_windows_system_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_path = Path(tmp) / "NetProxy-Pro-CA.cer"
            cert_path.write_text("fake cert", encoding="utf-8")

            with patch.object(certificate_router.platform, "system", return_value="Windows"), \
                patch.object(certificate_router, "_write_friendly_certificate", return_value=cert_path), \
                patch.object(certificate_router.subprocess, "Popen") as popen:
                response = self.client.post("/api/cert/open-installer")

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload["success"])
            self.assertEqual(payload["data"]["platform"], "Windows")
            self.assertEqual(payload["data"]["installer"], "Windows 证书安装向导")
            self.assertEqual(payload["data"]["trust_store"], "受信任的根证书颁发机构")
            self.assertTrue(payload["data"]["requires_user_approval"])
            popen.assert_called_once()
            self.assertEqual(
                popen.call_args.args[0],
                ["rundll32.exe", "cryptext.dll,CryptExtOpenCER", str(cert_path)],
            )


if __name__ == "__main__":
    unittest.main()
