"""Create the demo branch, services, counters and accounts.

Usage (PowerShell, from the backend folder):
    uv run python -m scripts.seed

Inside Docker:
    docker compose exec backend python -m scripts.seed
"""

import asyncio

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import SessionFactory, engine
from app.services.seed import seed_demo


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_output=False)
    logger = get_logger("seed")

    async with SessionFactory() as session:
        report = await seed_demo(
            session,
            admin_password=settings.seed_admin_password,
            staff_password=settings.seed_staff_password,
        )
    await engine.dispose()

    logger.info("seed_finished", created=report.created, already_present=report.existing)
    print(f"Created: {', '.join(report.created) or 'nothing'}")
    print("Demo accounts: admin@dawri.test, staff1@dawri.test, staff2@dawri.test")
    print("Passwords: SEED_ADMIN_PASSWORD and SEED_STAFF_PASSWORD (see .env.example)")


if __name__ == "__main__":
    asyncio.run(main())
