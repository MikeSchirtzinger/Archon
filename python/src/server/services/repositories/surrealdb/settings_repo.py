"""SurrealDB implementation of SettingsRepository.

Handles only raw DB operations for the setting table.
Encryption/decryption logic stays in the CredentialService.
"""

from typing import Any

from ....config.logfire_config import get_logger
from .client import get_surreal_client

logger = get_logger(__name__)


def _strip_table_prefix(record_id: str) -> str:
    """Strip 'table:' prefix from SurrealDB record IDs."""
    if ":" in record_id:
        return record_id.split(":", 1)[1]
    return record_id


class SurrealSettingsRepository:
    """SurrealDB-backed settings repository."""

    async def get_all_settings(self) -> list[dict[str, Any]]:
        """Get all settings from the database."""
        client = await get_surreal_client()
        result = await client.query("SELECT * FROM setting")

        settings = []
        if result and len(result) > 0 and result[0].get("result"):
            settings = result[0]["result"]
            for setting in settings:
                if "id" in setting:
                    setting["id"] = _strip_table_prefix(str(setting["id"]))

        return settings

    async def get_setting(self, key: str) -> dict[str, Any] | None:
        """Get a single setting by key."""
        client = await get_surreal_client()
        result = await client.query("SELECT * FROM setting WHERE key = $key", {"key": key})

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records:
                record = records[0]
                if "id" in record:
                    record["id"] = _strip_table_prefix(str(record["id"]))
                return record

        return None

    async def upsert_setting(self, key: str, value: str, **kwargs: Any) -> dict[str, Any]:
        """Create or update a setting using ON DUPLICATE KEY UPDATE."""
        client = await get_surreal_client()

        data: dict[str, Any] = {
            "key": key,
            "value": value,
            "updated_at": "time::now()",
        }

        # Add optional fields from kwargs
        for field in ("encrypted_value", "is_encrypted", "category", "description"):
            if field in kwargs:
                data[field] = kwargs[field]

        result = await client.query(
            """
            INSERT INTO setting {
                key: $key,
                value: $value,
                encrypted_value: $encrypted_value,
                is_encrypted: $is_encrypted,
                category: $category,
                description: $description,
                updated_at: time::now()
            }
            ON DUPLICATE KEY UPDATE
                value = $value,
                encrypted_value = $encrypted_value,
                is_encrypted = $is_encrypted,
                category = $category,
                description = $description,
                updated_at = time::now()
            """,
            {
                "key": key,
                "value": value,
                "encrypted_value": kwargs.get("encrypted_value"),
                "is_encrypted": kwargs.get("is_encrypted", False),
                "category": kwargs.get("category"),
                "description": kwargs.get("description"),
            },
        )

        if result and len(result) > 0 and result[0].get("result"):
            record = result[0]["result"][0]
            if "id" in record:
                record["id"] = _strip_table_prefix(str(record["id"]))
            return record

        # Return the data we sent if upsert doesn't return data
        return data

    async def delete_setting(self, key: str) -> bool:
        """Delete a setting."""
        client = await get_surreal_client()
        await client.query("DELETE FROM setting WHERE key = $key", {"key": key})
        return True

    async def get_all_prompts(self) -> list[dict[str, Any]]:
        """Get all prompts from prompt table."""
        client = await get_surreal_client()
        result = await client.query("SELECT * FROM prompt")

        prompts = []
        if result and len(result) > 0 and result[0].get("result"):
            prompts = result[0]["result"]
            for prompt in prompts:
                if "id" in prompt:
                    prompt["id"] = _strip_table_prefix(str(prompt["id"]))

        return prompts
