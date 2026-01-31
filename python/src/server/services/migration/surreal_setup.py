"""
SurrealDB schema setup tool.

Usage:
    python -m src.server.services.migration.surreal_setup

Or via Docker Compose migration service.
"""

import asyncio
import sys

from ...config.logfire_config import get_logger
from ..repositories.surrealdb.client import close_surreal_client, get_surreal_client
from ..repositories.surrealdb.schema import setup_schema

logger = get_logger(__name__)


async def main():
    """Set up SurrealDB schema."""
    logger.info("Starting SurrealDB schema setup...")

    try:
        client = await get_surreal_client()
        await setup_schema(client)

        # Verify
        result = await client.query("INFO FOR DB")
        logger.info(f"Schema setup complete. DB info: {result}")

        await close_surreal_client()
        logger.info("Done.")

    except Exception as e:
        logger.error(f"Schema setup failed: {e}", exc_info=True)
        await close_surreal_client()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
