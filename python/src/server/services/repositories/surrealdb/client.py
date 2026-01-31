"""SurrealDB client connection manager."""

import asyncio
from typing import Any

from surrealdb import Surreal

from ....config.config import get_config
from ....config.logfire_config import get_logger

logger = get_logger(__name__)
_surreal_client: Any = None
_connection_lock = asyncio.Lock()


async def get_surreal_client() -> Any:
    """Get shared SurrealDB client, initializing if needed."""
    global _surreal_client
    if _surreal_client is not None:
        return _surreal_client

    async with _connection_lock:
        if _surreal_client is not None:
            return _surreal_client

        config = get_config()
        if config.surrealdb is None:
            raise ValueError("SurrealDB configuration not available")

        sc = config.surrealdb
        client = Surreal(sc.url)
        await client.connect()
        await client.signin({"user": sc.username, "pass": sc.password})
        await client.use(sc.namespace, sc.database)

        logger.info(f"Connected to SurrealDB at {sc.url} ({sc.namespace}/{sc.database})")
        _surreal_client = client
        return client


async def close_surreal_client():
    """Close the SurrealDB connection."""
    global _surreal_client
    if _surreal_client is not None:
        await _surreal_client.close()
        _surreal_client = None
        logger.info("SurrealDB connection closed")


async def health_check() -> dict[str, Any]:
    """Check SurrealDB connection health."""
    try:
        client = await get_surreal_client()
        result = await client.query("INFO FOR DB")
        return {"status": "healthy", "backend": "surrealdb", "info": result}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}
