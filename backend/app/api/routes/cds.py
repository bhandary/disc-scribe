from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Request, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from typing import Optional
from uuid import UUID
from sse_starlette.sse import EventSourceResponse

from app.core.auth import get_current_user
from app.core.database import AsyncSessionLocal, get_db
from app.models.cd import CD
from app.models.user import User
from app.schemas.cd import CDResponse, CDSearchResponse, to_cd_response
from app.services.csv_import import upload_csv as import_csv
from app.services.deep_agent import DeepAgentEnricher
from app.core.config import get_runtime_keys

router = APIRouter(prefix="/api/cds", tags=["cds"])


@router.post("/upload-csv")
async def upload_csv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Upload and process CSV file with CD data"""
    return await import_csv(file, db, user)


@router.get("/search", response_model=CDSearchResponse)
async def search_cds(
    q: Optional[str] = Query(None, description="Omni-search query"),
    artist: Optional[str] = Query(None),
    album_name: Optional[str] = Query(None),
    lyricist: Optional[str] = Query(None),
    genre: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Multi-field fuzzy search with pg_trgm, limited to the signed-in user's shelf."""
    
    offset = (page - 1) * limit
    
    # Rows with no owner (imported before accounts) stay hidden.
    conditions = [CD.user_id == user.id]
    
    if q:
        # Omni-search across all fields
        q_lower = f"%{q.lower()}%"
        conditions.append(
            or_(
                CD.artist.ilike(q_lower),
                CD.album_name.ilike(q_lower),
                CD.lyricist.ilike(q_lower),
                CD.genre.ilike(q_lower)
            )
        )
    
    if artist:
        conditions.append(CD.artist.ilike(f"%{artist}%"))
    if album_name:
        conditions.append(CD.album_name.ilike(f"%{album_name}%"))
    if lyricist:
        conditions.append(CD.lyricist.ilike(f"%{lyricist}%"))
    if genre:
        conditions.append(CD.genre.ilike(f"%{genre}%"))
    
    stmt = select(CD).where(*conditions).offset(offset).limit(limit)
    count_stmt = select(func.count()).select_from(CD).where(*conditions)
    
    result = await db.execute(stmt)
    cds = result.scalars().all()
    
    count_result = await db.execute(count_stmt)
    total = count_result.scalar()
    
    cd_responses = []
    needs_enrichment_count = 0
    
    for cd in cds:
        if cd.ai_summary is None:
            needs_enrichment_count += 1
        cd_responses.append(to_cd_response(cd))
    
    return CDSearchResponse(
        cds=cd_responses,
        total=total,
        page=page,
        limit=limit,
        needs_enrichment_count=needs_enrichment_count
    )


@router.get("/{cd_id}/enrich-stream")
async def enrich_cd_stream(
    cd_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Stream AI enrichment via SSE"""
    
    result = await db.execute(select(CD).where(CD.id == cd_id, CD.user_id == user.id))
    cd = result.scalar_one_or_none()
    
    if not cd:
        raise HTTPException(status_code=404, detail="CD not found")
    
    # Get runtime keys
    headers = dict(request.headers)
    keys = await get_runtime_keys(db, headers)
    
    if not keys["tavily"]:
        raise HTTPException(status_code=400, detail="Tavily API key not configured")
    
    if not keys["anthropic"] and not keys["openai"]:
        raise HTTPException(status_code=400, detail="LLM API key not configured")

    # Snapshot fields the stream needs. The request session is closed when this
    # handler returns; the generator opens its own session to persist the result.
    artist = cd.artist
    album_name = cd.album_name
    lyricist = cd.lyricist
    genre = cd.genre
    owner_id = user.id
    
    async def event_generator():
        try:
            # Initialize Deep Agent
            enricher = DeepAgentEnricher(
                tavily_key=keys["tavily"],
                anthropic_key=keys["anthropic"],
                openai_key=keys["openai"],
                model=keys["llm_model"]
            )
            
            # Stream enrichment
            async for event in enricher.enrich_cd_stream(
                artist=artist,
                album_name=album_name,
                lyricist=lyricist,
                genre=genre
            ):
                event_type = event.get("type", "message")
                event_data = event.get("data", {})
                
                if event_type == "complete":
                    # Save to database on a session that lives for this write,
                    # not the request-scoped session closed after the handler returns.
                    async with AsyncSessionLocal() as stream_db:
                        stream_result = await stream_db.execute(
                            select(CD).where(CD.id == cd_id, CD.user_id == owner_id)
                        )
                        stream_cd = stream_result.scalar_one_or_none()
                        if stream_cd is None:
                            raise HTTPException(status_code=404, detail="CD not found")
                        stream_cd.ai_summary = event_data.get("summary")
                        stream_cd.ai_sources = event_data.get("sources", [])
                        await stream_db.commit()
                
                yield {
                    "event": event_type,
                    "data": event_data
                }
        
        except Exception as e:
            yield {
                "event": "error",
                "data": {"message": str(e)}
            }
    
    return EventSourceResponse(event_generator())


@router.get("/{cd_id}", response_model=CDResponse)
async def get_cd(
    cd_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get single CD by ID, only if it belongs to the signed-in user."""
    result = await db.execute(select(CD).where(CD.id == cd_id, CD.user_id == user.id))
    cd = result.scalar_one_or_none()
    
    if not cd:
        raise HTTPException(status_code=404, detail="CD not found")
    
    return to_cd_response(cd)
