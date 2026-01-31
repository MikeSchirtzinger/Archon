"""SurrealDB implementation of ProjectRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from .client import get_surreal_client

logger = get_logger(__name__)


def _strip_table_prefix(record_id: str) -> str:
    """Strip 'table:' prefix from SurrealDB record IDs."""
    if ":" in record_id:
        return record_id.split(":", 1)[1]
    return record_id


class SurrealProjectRepository:
    """SurrealDB-backed project repository."""

    async def create_project(self, project_data: dict[str, Any]) -> dict[str, Any]:
        """Create a project."""
        client = await get_surreal_client()

        result = await client.query("CREATE project CONTENT $data", {"data": project_data})

        if result and len(result) > 0 and result[0].get("result"):
            record = result[0]["result"][0]
            if "id" in record:
                record["id"] = _strip_table_prefix(str(record["id"]))
            return record

        raise ValueError("Failed to create project - database returned no data")

    async def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Get a project by ID with linked sources."""
        client = await get_surreal_client()

        result = await client.query("SELECT * FROM project WHERE id = $id", {"id": f"project:{project_id}"})

        if not result or len(result) == 0 or not result[0].get("result"):
            return None

        records = result[0]["result"]
        if not records:
            return None

        project = records[0]
        if "id" in project:
            project["id"] = _strip_table_prefix(str(project["id"]))

        # Get linked sources via links_to relation
        technical_sources = []
        business_sources = []

        try:
            # Query links_to edges for this project
            links_result = await client.query(
                "SELECT out AS source_id, link_type FROM links_to WHERE in = $project_id",
                {"project_id": f"project:{project_id}"},
            )

            technical_source_ids = []
            business_source_ids = []

            if links_result and len(links_result) > 0 and links_result[0].get("result"):
                for link in links_result[0]["result"]:
                    source_id = _strip_table_prefix(str(link.get("source_id", "")))
                    link_type = link.get("link_type")

                    if link_type == "technical":
                        technical_source_ids.append(source_id)
                    elif link_type == "business":
                        business_source_ids.append(source_id)

            # Fetch technical sources
            if technical_source_ids:
                tech_result = await client.query("SELECT * FROM source WHERE id IN $ids", {"ids": technical_source_ids})
                if tech_result and len(tech_result) > 0 and tech_result[0].get("result"):
                    technical_sources = tech_result[0]["result"]
                    for src in technical_sources:
                        if "id" in src:
                            src["id"] = _strip_table_prefix(str(src["id"]))

            # Fetch business sources
            if business_source_ids:
                biz_result = await client.query("SELECT * FROM source WHERE id IN $ids", {"ids": business_source_ids})
                if biz_result and len(biz_result) > 0 and biz_result[0].get("result"):
                    business_sources = biz_result[0]["result"]
                    for src in business_sources:
                        if "id" in src:
                            src["id"] = _strip_table_prefix(str(src["id"]))

        except Exception as e:
            logger.warning(f"Failed to retrieve linked sources for project {project_id}: {e}")

        project["technical_sources"] = technical_sources
        project["business_sources"] = business_sources

        return project

    async def list_projects(self, include_content: bool = True) -> list[dict[str, Any]]:
        """List all projects ordered by creation date."""
        client = await get_surreal_client()

        result = await client.query("SELECT * FROM project ORDER BY created_at DESC")

        projects = []
        if result and len(result) > 0 and result[0].get("result"):
            projects = result[0]["result"]
            for project in projects:
                if "id" in project:
                    project["id"] = _strip_table_prefix(str(project["id"]))

        return projects

    async def update_project(self, project_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a project."""
        client = await get_surreal_client()

        # Build SET clause
        set_parts = []
        params = {"id": f"project:{project_id}"}

        for key, value in updates.items():
            param_name = f"update_{key}"
            set_parts.append(f"{key} = ${param_name}")
            params[param_name] = value

        set_parts.append("updated_at = time::now()")
        set_clause = ", ".join(set_parts)

        result = await client.query(f"UPDATE $id SET {set_clause} RETURN AFTER", params)

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records:
                record = records[0]
                if "id" in record:
                    record["id"] = _strip_table_prefix(str(record["id"]))
                return record

        # If update didn't return data, fetch to verify it exists
        get_result = await client.query("SELECT * FROM project WHERE id = $id", {"id": f"project:{project_id}"})
        if get_result and len(get_result) > 0 and get_result[0].get("result"):
            records = get_result[0]["result"]
            if records:
                record = records[0]
                if "id" in record:
                    record["id"] = _strip_table_prefix(str(record["id"]))
                return record

        raise ValueError(f"Project {project_id} not found")

    async def delete_project(self, project_id: str) -> bool:
        """Delete a project and associated tasks."""
        client = await get_surreal_client()

        # First check if project exists
        check = await client.query("SELECT id FROM project WHERE id = $id", {"id": f"project:{project_id}"})
        if not check or len(check) == 0 or not check[0].get("result") or not check[0]["result"]:
            return False

        # Delete associated tasks
        await client.query("DELETE FROM task WHERE project_id = $project_id", {"project_id": project_id})

        # Delete the project
        await client.query("DELETE FROM project WHERE id = $id", {"id": f"project:{project_id}"})

        return True

    async def get_project_features(self, project_id: str) -> list[dict[str, Any]]:
        """Get features for a project from the features array field."""
        client = await get_surreal_client()

        result = await client.query("SELECT features FROM project WHERE id = $id", {"id": f"project:{project_id}"})

        if not result or len(result) == 0 or not result[0].get("result"):
            return []

        records = result[0]["result"]
        if not records:
            return []

        features = records[0].get("features", [])
        feature_options = []

        for feature in features:
            if isinstance(feature, dict) and "data" in feature and "label" in feature["data"]:
                feature_options.append(
                    {
                        "id": feature.get("id", ""),
                        "label": feature["data"]["label"],
                        "type": feature["data"].get("type", ""),
                        "feature_type": feature.get("type", "page"),
                    }
                )

        return feature_options

    async def create_version(self, version_data: dict[str, Any]) -> dict[str, Any]:
        """Create a document version snapshot in document_version table."""
        client = await get_surreal_client()

        result = await client.query("CREATE document_version CONTENT $data", {"data": version_data})

        if result and len(result) > 0 and result[0].get("result"):
            record = result[0]["result"][0]
            if "id" in record:
                record["id"] = _strip_table_prefix(str(record["id"]))
            return record

        raise ValueError("Failed to create version - database returned no data")

    async def get_version_history(
        self, project_id: str, field_name: str | None = None
    ) -> list[dict[str, Any]]:
        """Get version history for a project, optionally filtered by field."""
        client = await get_surreal_client()

        if field_name:
            query = "SELECT * FROM document_version WHERE project_id = $project_id AND field_name = $field_name ORDER BY version_number DESC"
            params = {"project_id": project_id, "field_name": field_name}
        else:
            query = "SELECT * FROM document_version WHERE project_id = $project_id ORDER BY version_number DESC"
            params = {"project_id": project_id}

        result = await client.query(query, params)

        versions = []
        if result and len(result) > 0 and result[0].get("result"):
            versions = result[0]["result"]
            for version in versions:
                if "id" in version:
                    version["id"] = _strip_table_prefix(str(version["id"]))

        return versions

    async def get_version(
        self, project_id: str, field_name: str, version_number: int
    ) -> dict[str, Any] | None:
        """Get a specific version by project, field, and version number."""
        client = await get_surreal_client()

        result = await client.query(
            "SELECT * FROM document_version WHERE project_id = $project_id AND field_name = $field_name AND version_number = $version_number",
            {"project_id": project_id, "field_name": field_name, "version_number": version_number},
        )

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records:
                record = records[0]
                if "id" in record:
                    record["id"] = _strip_table_prefix(str(record["id"]))
                return record

        return None

    async def get_highest_version_number(self, project_id: str, field_name: str) -> int:
        """Get the highest version number for a project field."""
        client = await get_surreal_client()

        result = await client.query(
            "SELECT version_number FROM document_version WHERE project_id = $project_id AND field_name = $field_name ORDER BY version_number DESC LIMIT 1",
            {"project_id": project_id, "field_name": field_name},
        )

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records:
                return records[0]["version_number"]

        return 0

    async def link_project_source(self, project_id: str, source_id: str, source_type: str) -> bool:
        """Link a source to a project using a graph edge."""
        try:
            client = await get_surreal_client()

            # Create links_to edge from project to source
            await client.query(
                "RELATE $project_id->links_to->$source_id SET link_type = $link_type",
                {
                    "project_id": f"project:{project_id}",
                    "source_id": f"source:{source_id}",
                    "link_type": source_type,
                },
            )
            return True
        except Exception as e:
            logger.error(f"Failed to link source {source_id} to project {project_id}: {e}")
            return False

    async def unlink_project_sources_by_type(self, project_id: str, source_type: str) -> int:
        """Unlink all sources of a given type from a project."""
        try:
            client = await get_surreal_client()

            # Count existing links
            count_result = await client.query(
                "SELECT count() FROM links_to WHERE in = $project_id AND link_type = $link_type GROUP ALL",
                {"project_id": f"project:{project_id}", "link_type": source_type},
            )

            count = 0
            if count_result and len(count_result) > 0 and count_result[0].get("result"):
                records = count_result[0]["result"]
                if records:
                    count = records[0].get("count", 0)

            # Delete the links
            await client.query(
                "DELETE links_to WHERE in = $project_id AND link_type = $link_type",
                {"project_id": f"project:{project_id}", "link_type": source_type},
            )

            return count
        except Exception as e:
            logger.error(f"Failed to unlink {source_type} sources from project {project_id}: {e}")
            return 0
