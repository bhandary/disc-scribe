"""Table-driven encrypt/upsert for API key settings."""

import os
import unittest

from cryptography.fernet import Fernet

os.environ.setdefault("ENCRYPTION_SECRET", Fernet.generate_key().decode())
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://discvault:discvault@127.0.0.1:5432/discvault_auth_test",
)

from app.api.routes.settings import (
    _API_KEY_FIELDS,
    _encrypt_and_upsert_setting,
    update_api_keys,
)
from app.models.app_settings import AppSetting
from app.schemas.settings import APIKeyUpdate


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _FakeSession:
    def __init__(self, existing=None):
        self.existing = existing or {}
        self.added = []
        self.committed = False

    async def execute(self, stmt):
        key_name = None
        for criterion in getattr(stmt, "_where_criteria", ()):
            right = getattr(criterion, "right", None)
            value = getattr(right, "value", None)
            if isinstance(value, str):
                key_name = value
        return _Result(self.existing.get(key_name))

    def add(self, obj):
        self.added.append(obj)
        self.existing[obj.key_name] = obj

    async def commit(self):
        self.committed = True


class SettingsHelperTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.fernet = Fernet(os.environ["ENCRYPTION_SECRET"].encode())

    async def test_inserts_when_missing(self):
        db = _FakeSession()
        await _encrypt_and_upsert_setting(db, self.fernet, "TAVILY_API_KEY", "tvly-secret")
        self.assertEqual(len(db.added), 1)
        stored = db.added[0]
        self.assertEqual(stored.key_name, "TAVILY_API_KEY")
        self.assertEqual(self.fernet.decrypt(stored.encrypted_value.encode()).decode(), "tvly-secret")

    async def test_updates_existing_row(self):
        existing = AppSetting(key_name="LLM_MODEL", encrypted_value=self.fernet.encrypt(b"old").decode())
        db = _FakeSession({"LLM_MODEL": existing})
        await _encrypt_and_upsert_setting(db, self.fernet, "LLM_MODEL", "claude-haiku-5-5")
        self.assertEqual(db.added, [])
        self.assertEqual(
            self.fernet.decrypt(existing.encrypted_value.encode()).decode(),
            "claude-haiku-5-5",
        )

    async def test_update_api_keys_walks_the_table_in_order(self):
        db = _FakeSession()
        payload = APIKeyUpdate(
            tavily_api_key="tvly-a",
            openai_api_key="sk-b",
            llm_model="gpt-4o",
        )
        result = await update_api_keys(payload, db, user=None)
        self.assertTrue(db.committed)
        self.assertEqual(result["updated"], ["TAVILY_API_KEY", "OPENAI_API_KEY", "LLM_MODEL"])
        self.assertEqual([field for field, _ in _API_KEY_FIELDS], [
            "tavily_api_key",
            "anthropic_api_key",
            "openai_api_key",
            "llm_model",
        ])
        stored = {row.key_name: row.encrypted_value for row in db.added}
        self.assertEqual(self.fernet.decrypt(stored["TAVILY_API_KEY"].encode()).decode(), "tvly-a")
        self.assertNotIn("ANTHROPIC_API_KEY", stored)
