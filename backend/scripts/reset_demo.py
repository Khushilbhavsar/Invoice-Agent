"""Empties the app's own database and loads the sample invoices, ready for a demo.

python scripts/reset_demo.py          shows what would be deleted
python scripts/reset_demo.py --yes    does it
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import samples
from app.config import get_settings
from app.main import create_app
from app.services import DATABASE_AWAY

COLLECTIONS = ("invoices", "audit_log", "checkpoints", "checkpoint_writes")
APPROVED = ("01-same-state", "02-other-state", "03-mixed-rates", "04-rounded-total")


async def main(really: bool) -> None:
    app = create_app(get_settings())
    async with app.router.lifespan_context(app):
        services = app.state.services
        if services is None:
            sys.exit("Nothing was changed. " + DATABASE_AWAY)
        db, agent = services.db, services.agent
        own = await db.invoices.count_documents({"source": "live"})
        total = await db.invoices.count_documents({})
        print(f"Database '{db.name}' has {total} invoices. {own} of them are your own uploads.")
        if not really:
            print("Nothing was deleted. Add --yes to delete them all and load the samples.")
            return

        async for invoice in db.invoices.find({}, {"file.stored_name": 1}):
            (services.uploads / invoice["file"]["stored_name"]).unlink(missing_ok=True)
        for name in COLLECTIONS:
            await db.db[name].delete_many({})

        for name, sample in samples.all_samples().items():
            if name == "03-photo":
                continue  # the same bill as 03
            data = sample.path.read_bytes()
            invoice_id = await services.upload(data, sample.path.name, use_saved_result=True)
            await agent.wait_for(invoice_id)
            if name in APPROVED:
                version = (await db.get(invoice_id))["version"]
                await agent.decide(
                    invoice_id, {"action": "approve", "version": version, "name": "Demo"}
                )
        print("Loaded 12 samples. 4 are approved and 8 are waiting for review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--yes", action="store_true", help="really delete everything")
    asyncio.run(main(parser.parse_args().yes))
