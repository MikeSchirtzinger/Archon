"""Supabase implementation of SettingsRepository.

Handles only raw DB operations for the archon_settings table.
Encryption/decryption logic stays in the CredentialService.
"""

from typing import Any

from ....config.logfire_config import get_logger
from ...client_manager import get_supabase_client

logger = get_logger(__name__)


class SupabaseSettingsRepository:
    """Supabase-backed settings repository wrapping archon_settings table operations."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def get_all_settings(self) -> list[dict[str, Any]]:
        """Get all settings from the database."""
        response = self.client.table("archon_settings").select("*").execute()
        return response.data if response.data else []

    async def get_setting(self, key: str) -> dict[str, Any] | None:
        """Get a single setting by key."""
        response = (
            self.client.table("archon_settings")
            .select("*")
            .eq("key", key)
            .execute()
        )
        return response.data[0] if response.data else None

    async def upsert_setting(self, key: str, value: str, **kwargs: Any) -> dict[str, Any]:
        """Create or update a setting."""
        data: dict[str, Any] = {"key": key, "value": value}

        # Add optional fields from kwargs
        for field in ("encrypted_value", "is_encrypted", "category", "description"):
            if field in kwargs:
                data[field] = kwargs[field]

        response = (
            self.client.table("archon_settings")
            .upsert(data, on_conflict="key")
            .execute()
        )
        if response.data:
            return dict(response.data[0])
        # Return the data we sent if upsert doesn't return data
        return data

    async def delete_setting(self, key: str) -> bool:
        """Delete a setting."""
        self.client.table("archon_settings").delete().eq("key", key).execute()
        return True

    async def get_settings_by_category(self, category: str) -> list[dict[str, Any]]:
        """Get all settings for a specific category."""
        response = (
            self.client.table("archon_settings")
            .select("*")
            .eq("category", category)
            .execute()
        )
        return response.data if response.data else []

    async def get_all_prompts(self) -> list[dict[str, Any]]:
        """Get all prompts from archon_prompts table."""
        response = self.client.table("archon_prompts").select("*").execute()
        return response.data if response.data else []
