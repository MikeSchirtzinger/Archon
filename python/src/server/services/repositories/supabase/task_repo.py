"""Supabase implementation of TaskRepository."""

from datetime import datetime
from typing import Any

from ....config.logfire_config import get_logger
from ...client_manager import get_supabase_client

logger = get_logger(__name__)


class SupabaseTaskRepository:
    """Supabase-backed task repository wrapping archon_tasks table operations."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def create_task(self, task_data: dict[str, Any]) -> dict[str, Any]:
        """Create a task."""
        response = self.client.table("archon_tasks").insert(task_data).execute()
        if response.data:
            return dict(response.data[0])
        raise ValueError("Failed to create task - database returned no data")

    async def get_task(self, task_id: str) -> dict[str, Any] | None:
        """Get a task by ID."""
        response = (
            self.client.table("archon_tasks")
            .select("*")
            .eq("id", task_id)
            .execute()
        )
        return response.data[0] if response.data else None

    async def list_tasks(
        self,
        project_id: str | None = None,
        status: str | None = None,
        include_closed: bool = False,
        include_archived: bool = False,
        search_query: str | None = None,
    ) -> list[dict[str, Any]]:
        """List tasks with filtering."""
        query = self.client.table("archon_tasks").select("*")

        if project_id:
            query = query.eq("project_id", project_id)

        if status:
            query = query.eq("status", status)
        elif not include_closed:
            query = query.neq("status", "done")

        if search_query:
            search_terms = search_query.lower().split()
            if len(search_terms) == 1:
                term = search_terms[0]
                query = query.or_(
                    f"title.ilike.%{term}%,"
                    f"description.ilike.%{term}%,"
                    f"feature.ilike.%{term}%"
                )
            else:
                full_query = search_query.lower()
                query = query.or_(
                    f"title.ilike.%{full_query}%,"
                    f"description.ilike.%{full_query}%,"
                    f"feature.ilike.%{full_query}%"
                )

        if not include_archived:
            query = query.or_("archived.is.null,archived.is.false")

        response = (
            query.order("task_order", desc=False)
            .order("created_at", desc=False)
            .execute()
        )

        return response.data if response.data else []

    async def update_task(self, task_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a task."""
        response = (
            self.client.table("archon_tasks")
            .update(updates)
            .eq("id", task_id)
            .execute()
        )
        if response.data:
            return dict(response.data[0])
        raise ValueError(f"Task {task_id} not found")

    async def archive_task(self, task_id: str, archived_by: str = "mcp") -> bool:
        """Archive a task (soft delete)."""
        # Verify task exists and is not already archived
        task_response = (
            self.client.table("archon_tasks")
            .select("*")
            .eq("id", task_id)
            .execute()
        )
        if not task_response.data:
            return False

        task = task_response.data[0]
        if task.get("archived") is True:
            return False

        archive_data = {
            "archived": True,
            "archived_at": datetime.now().isoformat(),
            "archived_by": archived_by,
            "updated_at": datetime.now().isoformat(),
        }

        response = (
            self.client.table("archon_tasks")
            .update(archive_data)
            .eq("id", task_id)
            .execute()
        )
        return bool(response.data)

    async def get_task_counts_by_project(self) -> dict[str, dict[str, int]]:
        """Get task counts grouped by project_id and status."""
        response = (
            self.client.table("archon_tasks")
            .select("project_id, status")
            .or_("archived.is.null,archived.is.false")
            .execute()
        )

        if not response.data:
            return {}

        counts: dict[str, dict[str, int]] = {}
        for task in response.data:
            pid = task.get("project_id")
            task_status = task.get("status")
            if not pid or not task_status:
                continue

            if pid not in counts:
                counts[pid] = {"todo": 0, "doing": 0, "review": 0, "done": 0}

            if task_status in ("todo", "doing", "review", "done"):
                counts[pid][task_status] += 1

        return counts

    async def reorder_tasks(self, project_id: str, status: str, from_position: int) -> int:
        """Reorder tasks by incrementing task_order for tasks at or after from_position."""
        existing_response = (
            self.client.table("archon_tasks")
            .select("id, task_order")
            .eq("project_id", project_id)
            .eq("status", status)
            .gte("task_order", from_position)
            .execute()
        )

        if not existing_response.data:
            return 0

        count = 0
        for task in existing_response.data:
            new_order = task["task_order"] + 1
            self.client.table("archon_tasks").update({
                "task_order": new_order,
                "updated_at": datetime.now().isoformat(),
            }).eq("id", task["id"]).execute()
            count += 1

        return count
