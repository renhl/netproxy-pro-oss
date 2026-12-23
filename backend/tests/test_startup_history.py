import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.database import get_db
from app.models.request import Request, ensure_request_schema
from app.routers import requests as requests_router


class StartupHistoryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Request.__table__.create(self.engine)
        self.addCleanup(self.engine.dispose)
        self.sessions = sessionmaker(bind=self.engine)
        with self.sessions() as db:
            for day in (2, 0, 1):
                db.add(Request(
                    project_id=1, method="GET", url=f"https://example.test/{day}",
                    domain="example.test", path=f"/{day}", response_status=200,
                    created_at=datetime(2026, 1, 1) + timedelta(days=day),
                ))
            db.commit()
        self.app = FastAPI()
        self.app.include_router(requests_router.router)

        def database():
            with self.sessions() as session:
                yield session

        self.app.dependency_overrides[get_db] = database

        @self.app.get("/health")
        async def health():
            return {"status": "healthy"}

    def test_existing_database_gets_index_without_losing_history(self):
        with self.engine.begin() as connection:
            connection.execute(text("DROP INDEX IF EXISTS ix_np_requests_created_at"))
        ensure_request_schema(self.engine)
        ensure_request_schema(self.engine)
        indexes = {index["name"] for index in inspect(self.engine).get_indexes("np_requests")}
        self.assertIn("ix_np_requests_created_at", indexes)
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT count(*) FROM np_requests")).scalar(), 3)
            plan = str(connection.execute(text(
                "EXPLAIN QUERY PLAN SELECT * FROM np_requests ORDER BY created_at DESC LIMIT 50"
            )).all())
        self.assertIn("ix_np_requests_created_at", plan)
        self.assertNotIn("TEMP B-TREE", plan)

    def test_history_keeps_timestamp_order_and_pagination(self):
        with TestClient(self.app) as client:
            result = client.get("/api/requests/?page=2&page_size=1")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["total"], 3)
        self.assertEqual(result.json()["requests"][0]["path"], "/1")

    def test_slow_history_query_does_not_block_health(self):
        entered = threading.Event()
        release = threading.Event()

        def slow_query(connection, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT") and "np_requests" in statement:
                entered.set()
                release.wait(timeout=5)

        event.listen(self.engine, "before_cursor_execute", slow_query)
        self.addCleanup(event.remove, self.engine, "before_cursor_execute", slow_query)
        with TestClient(self.app) as client, ThreadPoolExecutor(max_workers=2) as executor:
            history = executor.submit(client.get, "/api/requests/")
            try:
                self.assertTrue(entered.wait(timeout=2), "history query did not start")
                health = executor.submit(client.get, "/health")
                self.assertEqual(health.result(timeout=1).json(), {"status": "healthy"})
                self.assertFalse(history.done(), "health must respond while the query is still waiting")
            finally:
                release.set()
            self.assertEqual(history.result(timeout=2).status_code, 200)


if __name__ == "__main__":
    unittest.main()
