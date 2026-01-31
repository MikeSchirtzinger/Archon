"""
Versioning Service Module for Archon

This module provides core business logic for document versioning operations
that can be shared between MCP tools and FastAPI endpoints.
"""

from datetime import datetime
from typing import Any

from ...config.logfire_config import get_logger

logger = get_logger(__name__)


class VersioningService:
    """Service class for document versioning operations"""

    def __init__(self, repos=None):
        """Initialize with optional repositories container"""
        self._repos = repos

    @property
    def repos(self):
        """Lazy-load repositories."""
        if self._repos is None:
            from ..repositories.factory import get_repositories
            self._repos = get_repositories()
        return self._repos

    async def create_version(
        self,
        project_id: str,
        field_name: str,
        content: dict[str, Any],
        change_summary: str = None,
        change_type: str = "update",
        document_id: str = None,
        created_by: str = "system",
    ) -> tuple[bool, dict[str, Any]]:
        """
        Create a version snapshot for a project JSONB field.

        Returns:
            Tuple of (success, result_dict)
        """
        try:
            # Get current highest version number for this project/field
            highest_version = await self.repos.projects.get_highest_version_number(
                project_id, field_name
            )
            next_version = highest_version + 1

            # Create new version record
            version_data = {
                "project_id": project_id,
                "field_name": field_name,
                "version_number": next_version,
                "content": content,
                "change_summary": change_summary or f"{change_type.capitalize()} {field_name}",
                "change_type": change_type,
                "document_id": document_id,
                "created_by": created_by,
                "created_at": datetime.now().isoformat(),
            }

            result = await self.repos.projects.create_version(version_data)

            return True, {
                "version": result,
                "project_id": project_id,
                "field_name": field_name,
                "version_number": next_version,
            }

        except Exception as e:
            logger.error(f"Error creating version: {e}")
            return False, {"error": f"Error creating version: {str(e)}"}

    async def list_versions(self, project_id: str, field_name: str = None) -> tuple[bool, dict[str, Any]]:
        """
        Get version history for project JSONB fields.

        Returns:
            Tuple of (success, result_dict)
        """
        try:
            versions = await self.repos.projects.get_version_history(project_id, field_name)

            return True, {
                "project_id": project_id,
                "field_name": field_name,
                "versions": versions,
                "total_count": len(versions),
            }

        except Exception as e:
            logger.error(f"Error getting version history: {e}")
            return False, {"error": f"Error getting version history: {str(e)}"}

    async def get_version_content(
        self, project_id: str, field_name: str, version_number: int
    ) -> tuple[bool, dict[str, Any]]:
        """
        Get the content of a specific version.

        Returns:
            Tuple of (success, result_dict)
        """
        try:
            version = await self.repos.projects.get_version(project_id, field_name, version_number)

            if version:
                return True, {
                    "version": version,
                    "content": version["content"],
                    "field_name": field_name,
                    "version_number": version_number,
                }
            else:
                return False, {"error": f"Version {version_number} not found for {field_name}"}

        except Exception as e:
            logger.error(f"Error getting version content: {e}")
            return False, {"error": f"Error getting version content: {str(e)}"}

    async def restore_version(
        self, project_id: str, field_name: str, version_number: int, restored_by: str = "system"
    ) -> tuple[bool, dict[str, Any]]:
        """
        Restore a project JSONB field to a specific version.

        Returns:
            Tuple of (success, result_dict)
        """
        try:
            # Get the version to restore
            version_to_restore = await self.repos.projects.get_version(
                project_id, field_name, version_number
            )

            if not version_to_restore:
                return False, {
                    "error": f"Version {version_number} not found for {field_name} in project {project_id}"
                }

            content_to_restore = version_to_restore["content"]

            # Get current content to create backup
            current_project = await self.repos.projects.get_project(project_id)
            if current_project:
                current_content = current_project.get(field_name, {})

                # Create backup version before restore
                backup_result = await self.create_version(
                    project_id=project_id,
                    field_name=field_name,
                    content=current_content,
                    change_summary=f"Backup before restoring to version {version_number}",
                    change_type="backup",
                    created_by=restored_by,
                )

                if not backup_result[0]:
                    logger.warning(f"Failed to create backup version: {backup_result[1]}")

            # Restore the content to project
            update_data = {field_name: content_to_restore, "updated_at": datetime.now().isoformat()}
            await self.repos.projects.update_project(project_id, update_data)

            # Create restore version record
            await self.create_version(
                project_id=project_id,
                field_name=field_name,
                content=content_to_restore,
                change_summary=f"Restored to version {version_number}",
                change_type="restore",
                created_by=restored_by,
            )

            return True, {
                "project_id": project_id,
                "field_name": field_name,
                "restored_version": version_number,
                "restored_by": restored_by,
            }

        except Exception as e:
            logger.error(f"Error restoring version: {e}")
            return False, {"error": f"Error restoring version: {str(e)}"}
