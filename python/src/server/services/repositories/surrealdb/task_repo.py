"""SurrealDB implementation of TaskRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from .client import get_surreal_client

logger = get_logger(__name__)


def _strip_table_prefix(record_id: str) -> str:
    """Strip 'table:' prefix from SurrealDB record IDs."""
    if ":" in record_id:
        return record_id.split(":", 1)[1]
    return record_id


class SurrealTaskRepository:
    """SurrealDB-backed task repository."""

    async def create_task(self, task_data: dict[str, Any]) -> dict[str, Any]:
        """Create a task."""
        client = await get_surreal_client()

        result = await client.query("CREATE task CONTENT $data", {"data": task_data})

        if result and len(result) > 0 and result[0].get("result"):
            record = result[0]["result"][0]
            if "id" in record:
                record["id"] = _strip_table_prefix(str(record["id"]))
            return record

        raise ValueError("Failed to create task - database returned no data")

    async def get_task(self, task_id: str) -> dict[str, Any] | None:
        """Get a task by ID."""
        client = await get_surreal_client()

        result = await client.query("SELECT * FROM task WHERE id = $id", {"id": f"task:{task_id}"})

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records:
                record = records[0]
                if "id" in record:
                    record["id"] = _strip_table_prefix(str(record["id"]))
                return record

        return None

    async def list_tasks(
        self,
        project_id: str | None = None,
        status: str | None = None,
        include_closed: bool = False,
        include_archived: bool = False,
        search_query: str | None = None,
    ) -> list[dict[str, Any]]:
        """List tasks with filtering."""
        client = await get_surreal_client()

        # Build WHERE clause
        where_clauses = []
        params: dict[str, Any] = {}

        if project_id:
            where_clauses.append("project_id = $project_id")
            params["project_id"] = project_id

        if status:
            where_clauses.append("status = $status")
            params["status"] = status
        elif not include_closed:
            where_clauses.append("status != 'done'")

        if search_query:
            search_lower = search_query.lower()
            where_clauses.append(
                "(string::lowercase(title) CONTAINS $search OR "
                "string::lowercase(description) CONTAINS $search OR "
                "string::lowercase(feature) CONTAINS $search)"
            )
            params["search"] = search_lower

        if not include_archived:
            where_clauses.append("(archived IS NONE OR archived = false)")

        where_clause = " AND ".join(where_clauses) if where_clauses else "true"

        result = await client.query(
            f"SELECT * FROM task WHERE {where_clause} ORDER BY task_order ASC, created_at ASC", params
        )

        tasks = []
        if result and len(result) > 0 and result[0].get("result"):
            tasks = result[0]["result"]
            for task in tasks:
                if "id" in task:
                    task["id"] = _strip_table_prefix(str(task["id"]))

        return tasks

    async def update_task(self, task_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a task."""
        client = await get_surreal_client()

        # Build SET clause
        set_parts = []
        params = {"id": f"task:{task_id}"}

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

        raise ValueError(f"Task {task_id} not found")

    async def archive_task(self, task_id: str, archived_by: str = "mcp") -> bool:
        """Archive a task (soft delete)."""
        client = await get_surreal_client()

        # Verify task exists and is not already archived
        check = await client.query("SELECT * FROM task WHERE id = $id", {"id": f"task:{task_id}"})

        if not check or len(check) == 0 or not check[0].get("result") or not check[0]["result"]:
            return False

        task = check[0]["result"][0]
        if task.get("archived") is True:
            return False

        # Archive the task
        result = await client.query(
            """
            UPDATE $id SET
                archived = true,
                archived_at = time::now(),
                archived_by = $archived_by,
                updated_at = time::now()
            RETURN AFTER
            """,
            {"id": f"task:{task_id}", "archived_by": archived_by},
        )

        return bool(result and len(result) > 0 and result[0].get("result"))

    async def get_task_counts_by_project(self) -> dict[str, dict[str, int]]:
        """Get task counts grouped by project_id and status."""
        client = await get_surreal_client()

        result = await client.query("SELECT project_id, status FROM task WHERE archived != true")

        if not result or len(result) == 0 or not result[0].get("result"):
            return {}

        counts: dict[str, dict[str, int]] = {}
        for task in result[0]["result"]:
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
        client = await get_surreal_client()

        result = await client.query(
            """
            UPDATE task
            SET task_order = task_order + 1, updated_at = time::now()
            WHERE project_id = $project_id
              AND status = $status
              AND task_order >= $from_position
            """,
            {"project_id": project_id, "status": status, "from_position": from_position},
        )

        count = 0
        if result and len(result) > 0 and result[0].get("result"):
            count = len(result[0]["result"])

        return count
