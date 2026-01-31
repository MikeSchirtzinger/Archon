"""Supabase implementation of ProjectRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from ...client_manager import get_supabase_client

logger = get_logger(__name__)


class SupabaseProjectRepository:
    """Supabase-backed project repository wrapping archon_projects table operations."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def create_project(self, project_data: dict[str, Any]) -> dict[str, Any]:
        """Create a project."""
        response = self.client.table("archon_projects").insert(project_data).execute()
        if response.data:
            return dict(response.data[0])
        raise ValueError("Failed to create project - database returned no data")

    async def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Get a project by ID with linked sources."""
        response = (
            self.client.table("archon_projects")
            .select("*")
            .eq("id", project_id)
            .execute()
        )
        if not response.data:
            return None

        project: dict[str, Any] = dict(response.data[0])

        # Get linked sources from the join table
        technical_sources: list[dict[str, Any]] = []
        business_sources: list[dict[str, Any]] = []

        try:
            sources_response = (
                self.client.table("archon_project_sources")
                .select("source_id, notes")
                .eq("project_id", project["id"])
                .execute()
            )

            technical_source_ids = []
            business_source_ids = []
            for source_link in sources_response.data or []:
                if source_link.get("notes") == "technical":
                    technical_source_ids.append(source_link["source_id"])
                elif source_link.get("notes") == "business":
                    business_source_ids.append(source_link["source_id"])

            if technical_source_ids:
                tech_response = (
                    self.client.table("archon_sources")
                    .select("*")
                    .in_("source_id", technical_source_ids)
                    .execute()
                )
                technical_sources = tech_response.data or []

            if business_source_ids:
                biz_response = (
                    self.client.table("archon_sources")
                    .select("*")
                    .in_("source_id", business_source_ids)
                    .execute()
                )
                business_sources = biz_response.data or []

        except Exception as e:
            logger.warning(f"Failed to retrieve linked sources for project {project['id']}: {e}")

        project["technical_sources"] = technical_sources
        project["business_sources"] = business_sources

        return project

    async def list_projects(self, include_content: bool = True) -> list[dict[str, Any]]:
        """List all projects ordered by creation date."""
        response = (
            self.client.table("archon_projects")
            .select("*")
            .order("created_at", desc=True)
            .execute()
        )
        return response.data if response.data else []

    async def update_project(self, project_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a project."""
        response = (
            self.client.table("archon_projects")
            .update(updates)
            .eq("id", project_id)
            .execute()
        )
        if response.data:
            return dict(response.data[0])

        # If update didn't return data, fetch to verify it exists
        get_response = (
            self.client.table("archon_projects")
            .select("*")
            .eq("id", project_id)
            .execute()
        )
        if get_response.data:
            return dict(get_response.data[0])
        raise ValueError(f"Project {project_id} not found")

    async def delete_project(self, project_id: str) -> bool:
        """Delete a project (tasks deleted by cascade)."""
        # Verify project exists
        check = (
            self.client.table("archon_projects")
            .select("id")
            .eq("id", project_id)
            .execute()
        )
        if not check.data:
            return False

        self.client.table("archon_projects").delete().eq("id", project_id).execute()
        return True

    async def get_project_features(self, project_id: str) -> list[dict[str, Any]]:
        """Get features for a project from the features JSONB field."""
        try:
            response = (
                self.client.table("archon_projects")
                .select("features")
                .eq("id", project_id)
                .single()
                .execute()
            )
        except Exception as e:
            error_message = str(e)
            if "The result contains 0 rows" in error_message or "PGRST116" in error_message:
                return []
            raise

        if not response.data:
            return []

        features = response.data.get("features", [])
        feature_options = []
        for feature in features:
            if isinstance(feature, dict) and "data" in feature and "label" in feature["data"]:
                feature_options.append({
                    "id": feature.get("id", ""),
                    "label": feature["data"]["label"],
                    "type": feature["data"].get("type", ""),
                    "feature_type": feature.get("type", "page"),
                })

        return feature_options

    async def create_version(self, version_data: dict[str, Any]) -> dict[str, Any]:
        """Create a document version snapshot in archon_document_versions table."""
        response = (
            self.client.table("archon_document_versions")
            .insert(version_data)
            .execute()
        )
        if response.data:
            return dict(response.data[0])
        raise ValueError("Failed to create version - database returned no data")

    async def get_version_history(
        self, project_id: str, field_name: str | None = None
    ) -> list[dict[str, Any]]:
        """Get version history for a project, optionally filtered by field."""
        query = (
            self.client.table("archon_document_versions")
            .select("*")
            .eq("project_id", project_id)
        )
        if field_name:
            query = query.eq("field_name", field_name)

        response = query.order("version_number", desc=True).execute()
        return response.data if response.data else []

    async def get_version(
        self, project_id: str, field_name: str, version_number: int
    ) -> dict[str, Any] | None:
        """Get a specific version by project, field, and version number."""
        response = (
            self.client.table("archon_document_versions")
            .select("*")
            .eq("project_id", project_id)
            .eq("field_name", field_name)
            .eq("version_number", version_number)
            .execute()
        )
        if response.data:
            return dict(response.data[0])
        return None

    async def get_highest_version_number(self, project_id: str, field_name: str) -> int:
        """Get the highest version number for a project field."""
        response = (
            self.client.table("archon_document_versions")
            .select("version_number")
            .eq("project_id", project_id)
            .eq("field_name", field_name)
            .order("version_number", desc=True)
            .limit(1)
            .execute()
        )
        if response.data:
            return response.data[0]["version_number"]
        return 0

    async def link_project_source(self, project_id: str, source_id: str, source_type: str) -> bool:
        """Link a source to a project."""
        try:
            self.client.table("archon_project_sources").insert({
                "project_id": project_id,
                "source_id": source_id,
                "notes": source_type,
            }).execute()
            return True
        except Exception as e:
            logger.error(f"Failed to link source {source_id} to project {project_id}: {e}")
            return False

    async def unlink_project_sources_by_type(self, project_id: str, source_type: str) -> int:
        """Unlink all sources of a given type from a project."""
        try:
            # First count existing links
            count_response = (
                self.client.table("archon_project_sources")
                .select("id", count="exact")
                .eq("project_id", project_id)
                .eq("notes", source_type)
                .execute()
            )
            count = len(count_response.data) if count_response.data else 0

            # Delete the links
            self.client.table("archon_project_sources").delete().eq(
                "project_id", project_id
            ).eq("notes", source_type).execute()

            return count
        except Exception as e:
            logger.error(f"Failed to unlink {source_type} sources from project {project_id}: {e}")
            return 0
