from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models.app_settings import AppSetting
from app.models.user import User
from app.schemas.settings import APIKeyUpdate, APIKeyStatus
from app.core.config import settings, mask_api_key, get_runtime_keys

router = APIRouter(prefix="/api/settings", tags=["settings"])

# Request field -> stored key name. Order is the order of `updated` in the response.
_API_KEY_FIELDS = (
    ("tavily_api_key", "TAVILY_API_KEY"),
    ("anthropic_api_key", "ANTHROPIC_API_KEY"),
    ("openai_api_key", "OPENAI_API_KEY"),
    ("llm_model", "LLM_MODEL"),
)


async def _encrypt_and_upsert_setting(db: AsyncSession, fernet, key_name: str, plaintext: str) -> None:
    """Encrypt one setting and insert or replace the stored ciphertext."""
    encrypted = fernet.encrypt(plaintext.encode()).decode()
    stmt = select(AppSetting).where(AppSetting.key_name == key_name)
    result = await db.execute(stmt)
    setting = result.scalar_one_or_none()

    if setting:
        setting.encrypted_value = encrypted
    else:
        db.add(AppSetting(key_name=key_name, encrypted_value=encrypted))


@router.get("/status", response_model=APIKeyStatus)
async def get_api_key_status(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get masked status of all API keys"""
    
    headers = dict(request.headers)
    keys = await get_runtime_keys(db, headers)
    
    return APIKeyStatus(
        tavily_configured=keys["tavily"] is not None,
        tavily_masked=mask_api_key(keys["tavily"]),
        anthropic_configured=keys["anthropic"] is not None,
        anthropic_masked=mask_api_key(keys["anthropic"]),
        openai_configured=keys["openai"] is not None,
        openai_masked=mask_api_key(keys["openai"]),
        llm_model=keys["llm_model"]
    )


@router.post("/keys")
async def update_api_keys(
    key_update: APIKeyUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Encrypt and store API keys in database"""
    
    fernet = settings.get_fernet()
    updated_keys = []

    for field, key_name in _API_KEY_FIELDS:
        value = getattr(key_update, field)
        if value:
            await _encrypt_and_upsert_setting(db, fernet, key_name, value)
            updated_keys.append(key_name)
    
    await db.commit()
    
    return {
        "message": "API keys updated successfully",
        "updated": updated_keys
    }
