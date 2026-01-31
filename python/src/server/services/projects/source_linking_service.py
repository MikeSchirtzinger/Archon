"""
Source Linking Service Module for Archon

This module provides centralized logic for managing project-source relationships,
handling both technical and business source associations.
"""

from typing import Any

from ...config.logfire_config import get_logger
from ..repositories.factory import Repositories, get_repositories

logger = get_logger(__name__)


class SourceLinkingService:
    """Service class for managing project-source relationships"""

    def __init__(self, repos: Repositories | None = None):
        """Initialize with optional repositories container"""
        self._repos = repos

    @property
    def repos(self) -> Repositories:
        """Lazy-load repositories."""
        if self._repos is None:
            self._repos = get_repositories()
        return self._repos

    async def get_project_sources(self, project_id: str) -> tuple[bool, dict[str, list[str]]]:
        """
        Get all linked sources for a project, separated by type.

        Returns:
            Tuple of (success, {"technical_sources": [...], "business_sources": [...]})
        """
        try:
            # Get project with linked sources from repository
            project = await self.repos.projects.get_project(project_id)

            if not project:
                return False, {
                    "error": f"Project {project_id} not found",
                    "technical_sources": [],
                    "business_sources": [],
                }

            # Extract source IDs from the linked source records
            technical_source_ids = [src.get("source_id") for src in project.get("technical_sources", [])]
            business_source_ids = [src.get("source_id") for src in project.get("business_sources", [])]

            return True, {
                "technical_sources": technical_source_ids,
                "business_sources": business_source_ids,
            }
        except Exception as e:
            logger.error(f"Error getting project sources: {e}")
            return False, {
                "error": f"Failed to retrieve linked sources: {str(e)}",
                "technical_sources": [],
                "business_sources": [],
            }

    async def update_project_sources(
        self,
        project_id: str,
        technical_sources: list[str] | None = None,
        business_sources: list[str] | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        """
        Update project sources, replacing existing ones if provided.

        Returns:
            Tuple of (success, result_dict with counts)
        """
        result = {
            "technical_success": 0,
            "technical_failed": 0,
            "business_success": 0,
            "business_failed": 0,
        }

        try:
            # Update technical sources if provided
            if technical_sources is not None:
                # Remove existing technical sources
                await self.repos.projects.unlink_project_sources_by_type(project_id, "technical")

                # Add new technical sources
                for source_id in technical_sources:
                    success = await self.repos.projects.link_project_source(
                        project_id, source_id, "technical"
                    )
                    if success:
                        result["technical_success"] += 1
                    else:
                        result["technical_failed"] += 1

            # Update business sources if provided
            if business_sources is not None:
                # Remove existing business sources
                await self.repos.projects.unlink_project_sources_by_type(project_id, "business")

                # Add new business sources
                for source_id in business_sources:
                    success = await self.repos.projects.link_project_source(
                        project_id, source_id, "business"
                    )
                    if success:
                        result["business_success"] += 1
                    else:
                        result["business_failed"] += 1

            return True, result

        except Exception as e:
            logger.error(f"Error updating project sources: {e}")
            return False, {"error": str(e), **result}

    async def format_project_with_sources(self, project: dict[str, Any]) -> dict[str, Any]:
        """
        Format a project dict with its linked sources included.
        Also handles datetime conversion for JSON compatibility.

        Returns:
            Formatted project dict with technical_sources and business_sources
        """
        # Get linked sources
        success, sources = await self.get_project_sources(project["id"])
        if not success:
            logger.warning(f"Failed to get sources for project {project['id']}")
            sources = {"technical_sources": [], "business_sources": []}

        # Ensure datetime objects are converted to strings
        created_at = project.get("created_at", "")
        updated_at = project.get("updated_at", "")
        if hasattr(created_at, "isoformat"):
            created_at = created_at.isoformat()
        if hasattr(updated_at, "isoformat"):
            updated_at = updated_at.isoformat()

        return {
            "id": project["id"],
            "title": project["title"],
            "description": project.get("description", ""),
            "github_repo": project.get("github_repo"),
            "created_at": created_at,
            "updated_at": updated_at,
            "docs": project.get("docs", []),
            "features": project.get("features", []),
            "data": project.get("data", []),
            "technical_sources": sources["technical_sources"],
            "business_sources": sources["business_sources"],
            "pinned": project.get("pinned", False),
        }

    async def format_projects_with_sources(self, projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Format a list of projects with their linked sources.

        Returns:
            List of formatted project dicts
        """
        formatted_projects = []
        for project in projects:
            formatted_project = await self.format_project_with_sources(project)
            formatted_projects.append(formatted_project)
        return formatted_projects
