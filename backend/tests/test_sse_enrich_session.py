"""SSE enrich generator uses its own DB session, not the request session."""

import os
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://discvault:discvault@127.0.0.1:5432/discvault_auth_test",
)
os.environ.setdefault("ENCRYPTION_SECRET", "test-key-only-for-dev-32bytes")

from starlette.requests import Request

from app.api.routes import cds as cds_routes


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _Session:
    def __init__(self, cd):
        self.cd = cd
        self.committed = False
        self.execute_calls = 0

    async def execute(self, _stmt):
        self.execute_calls += 1
        return _ScalarResult(self.cd)

    async def commit(self):
        self.committed = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _Enricher:
    def __init__(self, **_kwargs):
        pass

    async def enrich_cd_stream(self, **_kwargs):
        yield {"type": "plan", "data": {"status": "Planning research strategy..."}}
        yield {"type": "tool_call", "data": {"tool": "tavily_search", "query": "q"}}
        yield {"type": "token", "data": {"content": "hello"}}
        yield {"type": "complete", "data": {"summary": "Notes", "sources": [{"url": "https://example.com"}]}}


class SseEnrichSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_writes_on_a_stream_session(self):
        cd_id = uuid.uuid4()
        user_id = uuid.uuid4()
        request_cd = SimpleNamespace(
            id=cd_id,
            artist="The Beatles",
            album_name="Abbey Road",
            lyricist="Lennon",
            genre="Rock",
        )
        stream_cd = SimpleNamespace(
            id=cd_id,
            artist="The Beatles",
            album_name="Abbey Road",
            lyricist="Lennon",
            genre="Rock",
            ai_summary=None,
            ai_sources=None,
        )
        request_db = _Session(request_cd)
        stream_db = _Session(stream_cd)
        user = SimpleNamespace(id=user_id)
        request = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})

        with patch.object(
            cds_routes,
            "get_runtime_keys",
            AsyncMock(return_value={
                "tavily": "tvly",
                "anthropic": "anth",
                "openai": None,
                "llm_model": "claude-haiku-5-5",
            }),
        ), patch.object(cds_routes, "DeepAgentEnricher", _Enricher), patch.object(
            cds_routes, "AsyncSessionLocal", lambda: stream_db
        ):
            response = await cds_routes.enrich_cd_stream(cd_id, request, request_db, user)
            events = []
            async for item in response.body_iterator:
                events.append(item)

        self.assertEqual(
            [event["event"] for event in events],
            ["plan", "tool_call", "token", "complete"],
        )
        self.assertFalse(request_db.committed)
        self.assertTrue(stream_db.committed)
        self.assertEqual(stream_cd.ai_summary, "Notes")
        self.assertEqual(request_db.execute_calls, 1)
        self.assertEqual(stream_db.execute_calls, 1)

    async def test_enricher_error_keeps_the_error_event(self):
        cd_id = uuid.uuid4()
        request_cd = SimpleNamespace(
            id=cd_id,
            artist="The Beatles",
            album_name="Abbey Road",
            lyricist=None,
            genre="Rock",
        )
        request_db = _Session(request_cd)
        user = SimpleNamespace(id=uuid.uuid4())
        request = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})

        class _Boom(_Enricher):
            async def enrich_cd_stream(self, **_kwargs):
                yield {"type": "plan", "data": {"status": "Planning research strategy..."}}
                raise RuntimeError("upstream failed")

        with patch.object(
            cds_routes,
            "get_runtime_keys",
            AsyncMock(return_value={
                "tavily": "tvly",
                "anthropic": "anth",
                "openai": None,
                "llm_model": "claude-haiku-5-5",
            }),
        ), patch.object(cds_routes, "DeepAgentEnricher", _Boom):
            response = await cds_routes.enrich_cd_stream(cd_id, request, request_db, user)
            events = []
            async for item in response.body_iterator:
                events.append(item)

        self.assertEqual(events[0]["event"], "plan")
        self.assertEqual(events[1]["event"], "error")
        self.assertEqual(events[1]["data"]["message"], "upstream failed")
        self.assertFalse(request_db.committed)
