from fastapi import APIRouter

from app.queries import dashboard
from app.schemas import DashboardNumbers, to_row
from app.services import ServicesDep

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("")
async def get_dashboard(services: ServicesDep) -> DashboardNumbers:
    numbers = await dashboard(services.db)
    return DashboardNumbers(**numbers | {"recent": [to_row(row) for row in numbers["recent"]]})
