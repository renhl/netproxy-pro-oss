import gzip
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import quote

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mitmproxy import http
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from app.config import settings
from app.models.database import get_db
from app.models.request import Request, ensure_request_schema
from app.routers import requests as requests_router
from app.services.proxy_service import ProxyService
from app.services.request_cleanup_service import clear_captured_requests


class BinaryBodyTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Request.__table__.create(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        self.service = ProxyService()
        self.patches = [
            patch("app.services.proxy_service.SessionLocal", self.sessions),
            patch.object(requests_router, "proxy_service", self.service),
            patch.object(self.service, "_get_filter_config", return_value={"auto_save_enabled": True}),
            patch.object(self.service, "_schedule_broadcast"),
            patch.object(self.service, "_record_to_scenarios"),
            patch.object(self.service, "_update_scenarios_response"),
        ]
        for item in self.patches:
            item.start()
        app = FastAPI()
        app.include_router(requests_router.router)

        def database():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = database
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()

    def capture(self, content_type="application/octet-stream", response_body=b"\x00\xffresponse"):
        flow = SimpleNamespace(
            id="binary-flow",
            request=http.Request.make(
                "POST", "https://example.test/" + quote("报告.bin"), b"\x00\xffupload\r\n",
                {"Content-Type": "application/octet-stream"},
            ),
            response=http.Response.make(200, response_body, {"Content-Type": content_type}),
        )
        self.service._record_request_data(flow, "example.test", "/报告.bin")
        self.service._finalize_response_data(flow, self.service._build_response_data(flow))
        return flow, self.service.request_index[flow.id]["__db_id"]

    def test_auto_save_disabled_keeps_capture_and_downloads_in_memory(self):
        flow = SimpleNamespace(
            id="memory-only-flow",
            request=http.Request.make("POST", "https://example.test/upload", b"\x00\xffupload", {"Content-Type": "application/octet-stream"}),
            response=http.Response.make(200, b"\x00\xffresponse", {"Content-Type": "application/octet-stream"}),
        )
        with patch.object(self.service, "_get_filter_config", return_value={"auto_save_enabled": False}), patch("app.services.proxy_service.SessionLocal") as sessions:
            self.service._record_request_data(flow, "example.test", "/upload")
            self.service._finalize_response_data(flow, self.service._build_response_data(flow))
            synthetic = self.service.append_synthetic_exchange({
                "id": "memory-compose", "method": "GET", "url": "https://example.test/compose",
                "domain": "example.test", "path": "/compose", "timestamp": 1,
            }, {"response_status": 200, "response_body": "memory response", "status": "completed"})
            sessions.assert_not_called()
        self.assertEqual(synthetic["response_body"], "memory response")
        self.assertNotIn("__db_id", self.service.request_index[flow.id])
        for side, content in (("request", flow.request.content), ("response", flow.response.content)):
            response = self.client.get(f"/api/requests/{flow.id}/body/{side}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, content)
        with self.sessions() as db:
            self.assertEqual(db.query(Request).count(), 0)

    def test_disabling_auto_save_skips_inflight_response_write(self):
        flow, db_id = self.capture()
        flow.response.content = b"new response"
        with patch.object(self.service, "_get_filter_config", return_value={"auto_save_enabled": False}), patch("app.services.proxy_service.SessionLocal") as sessions:
            self.service._finalize_response_data(flow, self.service._build_response_data(flow))
            sessions.assert_not_called()
        self.assertEqual(self.client.get(f"/api/requests/{flow.id}/body/response").content, b"new response")
        with self.sessions() as db:
            self.assertNotEqual(db.get(Request, db_id).response_body_binary, b"new response")

    def test_binary_capture_downloads_exact_bytes_live_and_after_memory_clear(self):
        flow, db_id = self.capture()
        for side, content in (("request", flow.request.content), ("response", flow.response.content)):
            with self.subTest(side=side):
                downloaded = self.client.get(f"/api/requests/{flow.id}/body/{side}")
                self.assertEqual(downloaded.status_code, 200)
                self.assertEqual(downloaded.content, content)
                self.assertEqual(downloaded.headers["cache-control"], "no-store")
                self.assertEqual(downloaded.headers["content-type"], "application/octet-stream")
                self.assertIn("attachment;", downloaded.headers["content-disposition"])
                self.assertIn(quote("报告.bin"), downloaded.headers["content-disposition"])
                self.assertNotIn(f"__{side}_body_bytes", self.service.request_index[flow.id])

        with self.sessions() as db:
            stored = db.query(Request).one()
            self.assertIn("request_body_binary", inspect(stored).unloaded)
            self.assertIn("response_body_binary", inspect(stored).unloaded)
            self.assertEqual(stored.request_body_binary, flow.request.content)
            self.assertEqual(stored.response_body_binary, flow.response.content)
        live = self.client.get(f"/api/requests/{flow.id}").json()
        self.assertTrue(live["request_body_available"])
        self.assertTrue(live["response_body_available"])
        self.assertFalse(any(key.startswith("__") for key in live))

        self.service.clear_requests()
        for side, content in (("request", flow.request.content), ("response", flow.response.content)):
            downloaded = self.client.get(f"/api/requests/{db_id}/body/{side}")
            self.assertEqual(downloaded.status_code, 200)
            self.assertEqual(downloaded.content, content)
        history = self.client.get(f"/api/requests/{db_id}").json()
        self.assertTrue(history["response_body_available"])
        self.assertNotIn("response_body_binary", history)

    def test_empty_binary_bodies_are_valid_downloads(self):
        flow, db_id = self.capture(response_body=b"")
        flow.request.content = b""
        request_payload = self.service._request_body_payload(flow.request)
        request_id = "empty-request"
        self.service.append_synthetic_exchange({
            "id": request_id, "method": "POST", "url": flow.request.pretty_url,
            "domain": "example.test", "path": "/upload", "timestamp": 1,
            **request_payload,
        })
        request_db_id = self.service.request_index[request_id]["__db_id"]
        for identifier, side in ((flow.id, "response"), (db_id, "response"), (request_id, "request"), (request_db_id, "request")):
            downloaded = self.client.get(f"/api/requests/{identifier}/body/{side}")
            self.assertEqual(downloaded.status_code, 200)
            self.assertEqual(downloaded.content, b"")

    def test_image_over_preview_limit_keeps_downloadable_body(self):
        content = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 2048
        with patch.object(settings, "proxy_image_preview_max_size", 32):
            flow, db_id = self.capture("image/png", content)
        self.assertIsNone(self.service.get_image_preview(flow.id))
        self.assertTrue(self.service.request_index[flow.id]["response_image_preview_skipped"])
        self.service.clear_requests()
        downloaded = self.client.get(f"/api/requests/{db_id}/body/response")
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.content, content)
        self.assertEqual(downloaded.headers["content-type"], "image/png")

    def test_capture_preserves_decoded_entity_without_original_encoding_headers(self):
        flow, _ = self.capture()
        content = b"\x00\xffdecoded-body"
        flow.response.raw_content = gzip.compress(content)
        flow.response.headers["Content-Encoding"] = "gzip"
        self.service._finalize_response_data(flow, self.service._build_response_data(flow))
        downloaded = self.client.get(f"/api/requests/{flow.id}/body/response")
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.content, content)
        self.assertNotIn("content-encoding", downloaded.headers)
        self.assertEqual(int(downloaded.headers["content-length"]), len(content))

    def test_binary_above_text_capture_limit_is_not_truncated(self):
        content = bytes(range(256)) * 2048
        with patch.object(settings, "proxy_max_body_capture_size", 32):
            flow, _ = self.capture(response_body=content)
        downloaded = self.client.get(f"/api/requests/{flow.id}/body/response")
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.content, content)

    def test_history_listing_does_not_load_binary_columns(self):
        self.capture()
        statements = []

        def capture_sql(connection, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        event.listen(self.engine, "before_cursor_execute", capture_sql)
        try:
            listing = self.client.get("/api/requests/")
        finally:
            event.remove(self.engine, "before_cursor_execute", capture_sql)
        self.assertEqual(listing.status_code, 200)
        self.assertTrue(listing.json()["requests"][0]["response_body_available"])
        self.assertTrue(statements)
        self.assertNotIn("request_body_binary", "\n".join(statements))
        self.assertNotIn("response_body_binary", "\n".join(statements))

    def test_clear_removes_binary_downloads_from_memory_and_history(self):
        flow, db_id = self.capture()
        with patch("app.services.request_cleanup_service.proxy_service", self.service), self.sessions() as db:
            self.assertEqual(clear_captured_requests(db), 1)
        for request_id in (flow.id, db_id):
            for side in ("request", "response"):
                self.assertEqual(self.client.get(f"/api/requests/{request_id}/body/{side}").status_code, 404)

    def test_synthetic_binary_and_image_responses_are_persisted(self):
        for media_type in ("application/octet-stream", "image/png"):
            for content in (b"\x00\xffsynthetic", b""):
                with self.subTest(media_type=media_type, size=len(content)):
                    request_id = f"compose-{len(self.service.requests)}"
                    response_payload = requests_router._response_body_payload_for_replay(
                        httpx.Response(200, content=content, headers={"Content-Type": media_type}), request_id,
                    )
                    self.service.append_synthetic_exchange(
                        {"id": request_id, "method": "GET", "url": "https://example.test/data", "domain": "example.test", "path": "/data", "timestamp": 1},
                        {"response_status": 200, "response_headers": {"Content-Type": media_type}, **response_payload},
                    )
                    db_id = self.service.request_index[request_id]["__db_id"]
                    downloaded = self.client.get(f"/api/requests/{db_id}/body/response")
                    self.assertEqual(downloaded.status_code, 200)
                    self.assertEqual(downloaded.content, content)
                    self.assertNotIn("__response_body_bytes", self.service.request_index[request_id])

    def test_unpersisted_bytes_stay_available_without_entering_json_payloads(self):
        with patch.object(self.service, "_save_request_to_db", return_value=None):
            flow = SimpleNamespace(
                id="unsaved-flow",
                request=http.Request.make("POST", "https://example.test/upload", b"\x00\xffupload", {"Content-Type": "application/octet-stream"}),
            )
            self.service._record_request_data(flow, "example.test", "/upload")
        downloaded = self.client.get(f"/api/requests/{flow.id}/body/request")
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.content, flow.request.content)
        listing = self.client.get("/api/requests/live").json()["requests"][0]
        detail = self.client.get(f"/api/requests/{flow.id}").json()
        self.assertFalse(any(key.startswith("__") for key in listing))
        self.assertFalse(any(key.startswith("__") for key in detail))

    def test_failed_response_persistence_keeps_bytes_and_scenario_broadcast_omits_them(self):
        from app.services.scenario_service import scenario_service

        flow, _ = self.capture()
        content = b"\x00\xffnew-response"
        flow.response.content = content
        response_data = self.service._build_response_data(flow)
        with patch("app.services.proxy_service.SessionLocal", side_effect=RuntimeError("database unavailable")):
            self.service._finalize_response_data(flow, response_data)
        downloaded = self.client.get(f"/api/requests/{flow.id}/body/response")
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.content, content)
        with (
            patch.object(scenario_service, "recording_sessions", {1: {}}),
            patch.object(scenario_service, "update_request_response") as update,
        ):
            ProxyService._update_scenarios_response(self.service, flow.id, response_data)
        forwarded = update.call_args.args[2]
        self.assertFalse(any(key.startswith("__") for key in forwarded))
        self.assertEqual(forwarded["response_body_kind"], "binary")

    def test_missing_legacy_bytes_never_downloads_placeholder(self):
        with self.sessions() as db:
            stored = Request(project_id=1, method="GET", url="https://example.test/old.bin", domain="example.test", path="/old.bin", response_body="[二进制响应：application/octet-stream, 20 bytes]", extra={"response_body_kind": "binary"})
            db.add(stored)
            db.commit()
            db_id = stored.id
        for request_id in (db_id, "missing"):
            response = self.client.get(f"/api/requests/{request_id}/body/response")
            self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get(f"/api/requests/{db_id}/body/invalid").status_code, 422)

    def test_schema_migration_adds_binary_columns_when_extra_already_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            migration_engine = create_engine(f"sqlite:///{Path(directory) / 'legacy.db'}")
            try:
                with migration_engine.begin() as connection:
                    connection.execute(text("CREATE TABLE np_requests (id INTEGER PRIMARY KEY, created_at DATETIME, extra JSON)"))
                ensure_request_schema(migration_engine)
                ensure_request_schema(migration_engine)
                columns = {column["name"] for column in inspect(migration_engine).get_columns("np_requests")}
                self.assertTrue({"request_body_binary", "response_body_binary"}.issubset(columns))
            finally:
                migration_engine.dispose()

    def test_mysql_binary_columns_accept_bodies_larger_than_blob_limit(self):
        ddl = str(CreateTable(Request.__table__).compile(dialect=mysql.dialect()))
        self.assertIn("request_body_binary LONGBLOB", ddl)
        self.assertIn("response_body_binary LONGBLOB", ddl)


if __name__ == "__main__":
    unittest.main()
