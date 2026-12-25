from fastapi import APIRouter
from pymongo import timeout
from pymongo.errors import PyMongoError

from app.schemas import Health
from app.services import ServicesDep

router = APIRouter(prefix="/api/health", tags=["Health"])


@router.get("")
async def health(services: ServicesDep) -> Health:
    try:
        with timeout(3):
            await services.db.client.admin.command("ping")
        database = "ok"
    except PyMongoError:
        database = "unreachable"
    return Health(
        server="ok",
        database=database,
        ai="configured" if services.settings.has_ai_key else "sample_mode",
        model=services.settings.gemini_model,
    )
