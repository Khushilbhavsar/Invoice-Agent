from fastapi import APIRouter

from app import samples
from app.db import CLOSED
from app.errors import AppError
from app.schemas import Created, SampleDetails
from app.services import ServicesDep

router = APIRouter(prefix="/api/samples", tags=["Samples"])


@router.get("")
async def list_samples() -> list[SampleDetails]:
    return [
        SampleDetails(
            name=sample.name, title=sample.title, expected_problems=sample.expected_problems
        )
        for sample in samples.all_samples().values()
    ]


@router.post("/{name}", status_code=201)
async def run_sample(name: str, services: ServicesDep) -> Created:
    sample = samples.all_samples().get(name)
    if sample is None:
        raise AppError(404, "NOT_FOUND", "This sample does not exist.")
    # The duplicate samples only make sense if the invoice they copy is already there.
    if sample.load_first:
        first = samples.all_samples()[sample.load_first]
        exists = {"file.sha256": first.sha256, "status": {"$nin": CLOSED}}
        if await services.db.invoices.find_one(exists, {"_id": 1}) is None:
            first_id = await services.upload(first.path.read_bytes(), first.path.name, True)
            await services.agent.wait_for(first_id)
    return Created(id=await services.upload(sample.path.read_bytes(), sample.path.name, True))
