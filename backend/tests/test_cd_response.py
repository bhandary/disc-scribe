"""Serializer for one CD row."""

import unittest
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from app.schemas.cd import to_cd_response


class ToCdResponseTests(unittest.TestCase):
    def _cd(self, **overrides):
        now = datetime.now(timezone.utc)
        values = dict(
            id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
            artist="The Beatles",
            album_name="Abbey Road",
            lyricist="Lennon",
            genre="Rock",
            num_discs=1,
            cover_art_url=None,
            release_year=1969,
            ai_summary=None,
            ai_sources=None,
            created_at=now,
            updated_at=now,
        )
        values.update(overrides)
        return SimpleNamespace(**values)

    def test_needs_enrichment_when_summary_missing(self):
        response = to_cd_response(self._cd())
        self.assertTrue(response.needs_enrichment)
        self.assertEqual(response.album_name, "Abbey Road")
        self.assertIsNone(response.ai_summary)

    def test_enriched_row_does_not_need_enrichment(self):
        response = to_cd_response(
            self._cd(ai_summary="Notes", ai_sources=[{"title": "Wiki", "url": "https://example.com"}])
        )
        self.assertFalse(response.needs_enrichment)
        self.assertEqual(response.ai_summary, "Notes")
        self.assertEqual(response.ai_sources[0]["url"], "https://example.com")
