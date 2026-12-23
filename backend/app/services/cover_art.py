import asyncio
from uuid import UUID

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.cd import CD
from app.services.musicbrainz import MusicBrainzService


async def fetch_missing_cover_art(user_id: UUID):
    """Background task to fetch missing cover art for one user's shelf."""
    try:
        async with AsyncSessionLocal() as db:
            stmt = (
                select(CD)
                .where(CD.user_id == user_id, CD.cover_art_url.is_(None))
                .limit(50)
            )
            result = await db.execute(stmt)
            cds = result.scalars().all()

            for cd in cds:
                cover_url = await MusicBrainzService.fetch_cover_art(cd.artist, cd.album_name)
                if cover_url:
                    cd.cover_art_url = cover_url
                    await db.commit()
                    await asyncio.sleep(2)  # Rate limiting
    except Exception as e:
        print(f"Cover art fetch error: {e}")
