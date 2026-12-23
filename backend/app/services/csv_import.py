from fastapi import UploadFile, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import literal_column
from sqlalchemy.dialects.postgresql import insert as pg_insert
from typing import Optional
from uuid import UUID
import csv
import io
import uuid
from datetime import datetime, timezone
import asyncio

from app.models.cd import CD
from app.models.user import User
from app.services import cover_art


async def _upsert_cd(
    db: AsyncSession,
    *,
    user_id: UUID,
    artist: str,
    album_name: str,
    lyricist: Optional[str],
    genre: str,
    num_discs: int,
) -> bool:
    """Insert a CD or update the row that shares this user's lowercased artist and album.

    The conflict target is the expression unique index uq_artist_album_lowercase
    on (user_id, LOWER(artist), LOWER(album_name)). Another user's copy of the
    same album is a different key. A duplicate becomes an update of lyricist,
    genre, num_discs, and updated_at. ai_summary, cover art, the stored names,
    and user_id stay as they were. Returns True when this statement stored a
    new row. Postgres sets xmax to 0 only on the insert path of ON CONFLICT DO UPDATE.
    """
    now = datetime.now(timezone.utc)
    stmt = pg_insert(CD).values(
        id=uuid.uuid4(),
        user_id=user_id,
        artist=artist,
        album_name=album_name,
        lyricist=lyricist,
        genre=genre,
        num_discs=num_discs,
        created_at=now,
        updated_at=now,
    )
    excluded = stmt.excluded
    stmt = stmt.on_conflict_do_update(
        index_elements=[
            literal_column("user_id"),
            literal_column("lower(artist)"),
            literal_column("lower(album_name)"),
        ],
        set_={
            "lyricist": excluded.lyricist,
            "genre": excluded.genre,
            "num_discs": excluded.num_discs,
            "updated_at": excluded.updated_at,
        },
    ).returning(literal_column("(xmax = 0)").label("inserted"))
    result = await db.execute(stmt)
    return bool(result.scalar())


async def upload_csv(
    file: UploadFile,
    db: AsyncSession,
    user: User,
):
    """Upload and process CSV file with CD data"""
    
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="File must be a CSV")
    
    content = await file.read()
    csv_text = content.decode('utf-8-sig')
    csv_reader = csv.DictReader(io.StringIO(csv_text))
    
    # Normalize headers (case-insensitive)
    if csv_reader.fieldnames:
        normalized_fieldnames = [field.strip().lower() for field in csv_reader.fieldnames]
        csv_reader.fieldnames = normalized_fieldnames
    
    inserted = 0
    updated = 0
    errors = []
    pending = []
    
    for idx, row in enumerate(csv_reader, start=2):
        try:
            # Handle duplicate 'artist' columns by taking the first non-empty one
            artist = (row.get('artist') or '').strip()
            
            # Map flexible column names. Strip album_name the same way as artist
            # so "Abbey Road" and "Abbey Road " share one catalog key.
            album_name = (row.get('album_name') or row.get('album') or '').strip()
            lyricist = (row.get('lyricist') or '').strip() or None
            genre = (row.get('genre') or '').strip()
            num_discs_raw = row.get('num_discs') or row.get('discs', '1')
            
            if not artist or not album_name or not genre:
                errors.append({
                    "row": idx,
                    "error": "Missing required fields (artist, album_name, genre)"
                })
                continue
            
            try:
                num_discs = int(num_discs_raw)
                if num_discs < 1:
                    num_discs = 1
            except ValueError:
                num_discs = 1
            
            pending.append((idx, artist, album_name, lyricist, genre, num_discs))
            
        except Exception as e:
            errors.append({
                "row": idx,
                "error": str(e)
            })

    # Same lock order in every request: LOWER(artist), LOWER(album_name).
    # user_id is the same for every row of this upload, so it does not change
    # the order. Two uploads of one user wait on uq_artist_album_lowercase
    # without deadlocking. Another user's album is a different key.
    pending.sort(key=lambda item: (item[1].lower(), item[2].lower()))

    for idx, artist, album_name, lyricist, genre, num_discs in pending:
        try:
            if await _upsert_cd(
                db,
                user_id=user.id,
                artist=artist,
                album_name=album_name,
                lyricist=lyricist,
                genre=genre,
                num_discs=num_discs,
            ):
                inserted += 1
            else:
                updated += 1
        except Exception as e:
            errors.append({
                "row": idx,
                "error": str(e)
            })
    
    await db.commit()
    
    # Trigger background task for cover art (simplified - in production use celery/arq)
    asyncio.create_task(cover_art.fetch_missing_cover_art(user.id))
    
    return {
        "inserted": inserted,
        "updated": updated,
        "errors": errors
    }
