"""
SurrealDB Database Adapter

Implements the BaseDatabaseAdapter interface for SurrealDB backend.
"""

import builtins
import json
import os
import uuid
from datetime import datetime
from typing import Any

import aiohttp

from ...config.logfire_config import get_logger
from .base_database_adapter import BaseDatabaseAdapter

logger = get_logger(__name__)


class SurrealDBAdapter(BaseDatabaseAdapter):
    """SurrealDB implementation of the database adapter."""

    def __init__(self):
        """Initialize SurrealDB adapter with connection settings."""
        self.surreal_host = "surrealdb" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "localhost"
        self.surreal_port = "8000" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "9000"
        self.surreal_url = f"http://{self.surreal_host}:{self.surreal_port}/sql"

        self.headers = {
            "Accept": "application/json",
            "NS": "archon",
            "DB": "main"
        }

        self.auth = aiohttp.BasicAuth("root", "root")

    def _format_table_name(self, table: str) -> str:
        """Format table name for SurrealDB (remove archon_ prefix if present)."""
        if table.startswith("archon_"):
            return table[7:]  # Remove 'archon_' prefix
        return table

    def _generate_id(self) -> str:
        """Generate a SurrealDB-compatible ID (no hyphens)."""
        return str(uuid.uuid4()).replace('-', '_')

    async def _execute_query(self, query: str) -> tuple[bool, dict[str, Any]]:
        """Execute a SurrealDB query and parse the response."""
        try:
            # Always prepend USE NS DB to ensure namespace is set
            if "USE NS" not in query:
                query = f"USE NS archon DB main;\n{query}"

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.surreal_url,
                    data=query,
                    headers=self.headers,
                    auth=self.auth
                ) as resp:
                    if resp.status == 200:
                        response_data = await resp.json()

                        # Parse SurrealDB response format - handle multiple statements
                        results = []
                        errors = []

                        for i, result in enumerate(response_data):
                            if result.get("status") == "OK":
                                # Skip the USE NS result (first statement)
                                if i > 0 or "USE NS" not in query:
                                    results.append(result.get("result"))
                            elif result.get("status") == "ERR":
                                errors.append(result.get("result", "Unknown error"))

                        if errors:
                            return False, {"error": "; ".join(errors), "response": response_data}

                        # Return the last meaningful result
                        if results:
                            return True, {"result": results[-1] if len(results) == 1 else results}
                        else:
                            return True, {"result": []}
                    else:
                        error_text = await resp.text()
                        return False, {"error": f"HTTP {resp.status}: {error_text}"}

        except Exception as e:
            logger.error(f"Error executing SurrealDB query: {e}")
            return False, {"error": str(e)}

    def _clean_none_values(self, obj: Any) -> Any:
        """Recursively remove None values from nested structures."""
        if obj is None:
            return None
        elif isinstance(obj, dict):
            # Clean dictionary by removing None values and recursively cleaning nested structures
            return {k: self._clean_none_values(v) for k, v in obj.items() if v is not None}
        elif isinstance(obj, list):
            # Clean list by removing None values and recursively cleaning nested structures
            return [self._clean_none_values(item) for item in obj if item is not None]
        else:
            return obj

    def _sanitize_record_id(self, record_id: str) -> str:
        """Sanitize record ID for SurrealDB compatibility."""
        # Replace dots, hyphens, and other special characters with underscores
        # SurrealDB doesn't allow dots in record IDs as they're interpreted as property accessors
        import re
        # Replace any character that's not alphanumeric or underscore with underscore
        sanitized = re.sub(r'[^a-zA-Z0-9_]', '_', record_id)
        # Ensure it doesn't start with a number (SurrealDB requirement)
        if sanitized and sanitized[0].isdigit():
            sanitized = f"id_{sanitized}"
        return sanitized

    async def create(self, table: str, data: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        """Create a new record in SurrealDB."""
        try:
            table_name = self._format_table_name(table)

            # Clean the data - recursively remove any None values
            cleaned_data = self._clean_none_values(data)
            if not isinstance(cleaned_data, dict):
                cleaned_data = {}

            # For sources table, use UPSERT logic with specific ID
            if table == "archon_sources":
                # For sources, we need to maintain the source_id as the record ID
                record_id = data.get("source_id", data.get("id", ""))
                record_id = self._sanitize_record_id(record_id) if record_id else "unknown"
                # UPSERT will create if not exists, update if exists
                query = f"""
                USE NS archon DB main;
                UPSERT {table_name}:{record_id} CONTENT {json.dumps(cleaned_data)};
                """
            else:
                # For all other tables, use native UUID generation
                # This provides better integration with SurrealDB's graph features
                query = f"""
                USE NS archon DB main;
                CREATE {table_name}:uuid() CONTENT {json.dumps(cleaned_data)};
                """

            logger.info(f"SurrealDB {'UPDATE' if table == 'archon_sources' else 'CREATE'} query for {table_name}: {query[:500]}...")
            success, result = await self._execute_query(query)

            if success and result.get("result"):
                record = result["result"][0] if isinstance(result["result"], list) else result["result"]
                return True, {"record": record}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error creating record in {table}: {e}")
            return False, {"error": str(e)}

    async def read(self, table: str, record_id: str) -> tuple[bool, dict[str, Any]]:
        """Read a single record from SurrealDB."""
        try:
            table_name = self._format_table_name(table)
            record_id = self._sanitize_record_id(record_id)

            query = f"""
            USE NS archon DB main;
            SELECT * FROM {table_name}:{record_id};
            """

            success, result = await self._execute_query(query)

            if success and result.get("result"):
                records = result["result"]
                if records and len(records) > 0:
                    return True, {"record": records[0]}
                else:
                    return False, {"error": f"Record {record_id} not found"}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error reading record {record_id} from {table}: {e}")
            return False, {"error": str(e)}

    async def update(self, table: str, record_id: str, data: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        """Update a record in SurrealDB."""
        try:
            table_name = self._format_table_name(table)
            record_id = self._sanitize_record_id(record_id)

            # Clean the data - recursively remove any None values
            cleaned_data = self._clean_none_values(data)
            if not isinstance(cleaned_data, dict):
                cleaned_data = {}

            query = f"""
            USE NS archon DB main;
            UPDATE {table_name}:{record_id} MERGE {json.dumps(cleaned_data)};
            """

            success, result = await self._execute_query(query)

            if success and result.get("result"):
                record = result["result"][0] if isinstance(result["result"], list) else result["result"]
                return True, {"record": record}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error updating record {record_id} in {table}: {e}")
            return False, {"error": str(e)}

    async def delete(self, table: str, record_id: str) -> tuple[bool, dict[str, Any]]:
        """Delete a record from SurrealDB."""
        try:
            table_name = self._format_table_name(table)
            record_id = self._sanitize_record_id(record_id)

            query = f"""
            USE NS archon DB main;
            DELETE {table_name}:{record_id};
            """

            success, result = await self._execute_query(query)

            if success:
                return True, {"message": f"Record {record_id} deleted from {table}"}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error deleting record {record_id} from {table}: {e}")
            return False, {"error": str(e)}

    async def list(self, table: str, filters: dict[str, Any] | None = None,
                   limit: int | None = None, offset: int | None = None) -> tuple[bool, dict[str, Any]]:
        """List records from SurrealDB with optional filtering."""
        try:
            table_name = self._format_table_name(table)

            # Build WHERE clause
            where_clause = ""
            if filters:
                conditions = [f"{key} = {json.dumps(value)}" for key, value in filters.items()]
                where_clause = f"WHERE {' AND '.join(conditions)}"

            # Build LIMIT/START clause
            limit_clause = f"LIMIT {limit}" if limit else ""
            start_clause = f"START {offset}" if offset else ""

            query = f"""
            USE NS archon DB main;
            SELECT * FROM {table_name} {where_clause} {limit_clause} {start_clause};
            """

            success, result = await self._execute_query(query)

            if success:
                records = result.get("result", [])
                return True, {"records": records, "count": len(records)}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error listing records from {table}: {e}")
            return False, {"error": str(e)}

    async def query(self, query_string: str, params: dict[str, Any] | None = None) -> tuple[bool, dict[str, Any]]:
        """Execute a raw SurrealQL query."""
        try:
            # Prepend USE statement if not present
            if "USE NS" not in query_string:
                query_string = f"USE NS archon DB main;\n{query_string}"

            success, result = await self._execute_query(query_string)
            return success, result

        except Exception as e:
            logger.error(f"Error executing query: {e}")
            return False, {"error": str(e)}

    async def vector_search(self, table: str, embedding: builtins.list[float],
                           limit: int = 10, filters: dict[str, Any] | None = None) -> tuple[bool, dict[str, Any]]:
        """Perform vector similarity search in SurrealDB."""
        try:
            table_name = self._format_table_name(table)

            # Build WHERE clause for filters
            where_clause = ""
            if filters:
                conditions = [f"{key} = {json.dumps(value)}" for key, value in filters.items()]
                where_clause = f"AND {' AND '.join(conditions)}"

            # SurrealDB vector search query using vector::similarity::cosine
            query = f"""
            USE NS archon DB main;
            SELECT *,
                   vector::similarity::cosine(embedding, {json.dumps(embedding)}) AS similarity
            FROM {table_name}
            WHERE embedding IS NOT NULL AND embedding != NULL AND type::is::array(embedding) {where_clause}
            ORDER BY similarity DESC
            LIMIT {limit};
            """

            success, result = await self._execute_query(query)

            if success:
                return True, {"results": result.get("result", [])}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error performing vector search: {e}")
            return False, {"error": str(e)}

    async def create_relationship(self, from_table: str, from_id: str,
                                 to_table: str, to_id: str,
                                 relationship_type: str,
                                 properties: dict[str, Any] | None = None) -> tuple[bool, dict[str, Any]]:
        """Create a graph relationship in SurrealDB."""
        try:
            from_table = self._format_table_name(from_table)
            to_table = self._format_table_name(to_table)
            from_id = self._sanitize_record_id(from_id)
            to_id = self._sanitize_record_id(to_id)

            # Build properties string
            props_str = ""
            if properties:
                # Clean the properties - recursively remove any None values
                cleaned_props = self._clean_none_values(properties)
                if cleaned_props:
                    props_str = f"CONTENT {json.dumps(cleaned_props)}"

            query = f"""
            USE NS archon DB main;
            RELATE {from_table}:{from_id}->{relationship_type}->{to_table}:{to_id} {props_str};
            """

            success, result = await self._execute_query(query)

            if success and result.get("result"):
                return True, {"relationship": result["result"][0]}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error creating relationship: {e}")
            return False, {"error": str(e)}

    async def traverse_graph(self, start_id: str, relationship_type: str | None = None,
                            max_depth: int = 2) -> tuple[bool, dict[str, Any]]:
        """Traverse graph relationships in SurrealDB."""
        try:
            start_id = self._sanitize_record_id(start_id)

            # Determine table from ID format (table:id)
            if ":" in start_id:
                full_id = start_id
            else:
                # Assume it's a document if no table specified
                full_id = f"documents:{start_id}"

            # Build relationship filter
            rel_filter = f"->{relationship_type}" if relationship_type else ""

            # SurrealDB graph traversal query
            query = f"""
            USE NS archon DB main;
            SELECT * FROM {full_id}{rel_filter}..{max_depth};
            """

            success, result = await self._execute_query(query)

            if success:
                return True, {"traversal": result.get("result", [])}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error traversing graph: {e}")
            return False, {"error": str(e)}

    async def batch_create(self, table: str, records: builtins.list[dict[str, Any]]) -> tuple[bool, dict[str, Any]]:
        """Create multiple records in a batch."""
        try:
            table_name = self._format_table_name(table)

            # Build INSERT query for multiple records
            created_records = []
            queries = ["USE NS archon DB main;"]

            for record in records:
                record_id = record.get("id") or self._generate_id()
                record_id = self._sanitize_record_id(record_id)

                # Clean the record data - recursively remove any None values
                cleaned_record = self._clean_none_values(record)
                if not isinstance(cleaned_record, dict):
                    cleaned_record = {}

                queries.append(f"CREATE {table_name}:{record_id} CONTENT {json.dumps(cleaned_record)};")

            query = "\n".join(queries)

            success, result = await self._execute_query(query)

            if success:
                # Extract all created records from the result
                if isinstance(result.get("result"), list):
                    created_records = [r for r in result["result"] if r]

                return True, {"records": created_records, "count": len(created_records)}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error batch creating records in {table}: {e}")
            return False, {"error": str(e)}

    async def health_check(self) -> tuple[bool, dict[str, Any]]:
        """Check SurrealDB connection health."""
        try:
            query = """
            USE NS archon DB main;
            INFO FOR DB;
            """

            success, result = await self._execute_query(query)

            if success:
                return True, {"status": "healthy", "backend": "surrealdb", "info": result}
            else:
                return False, {"status": "unhealthy", "error": result.get("error")}

        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False, {"status": "unhealthy", "error": str(e)}

    # ================== PROJECT & TASK SPECIFIC METHODS ==================

    async def create_project_with_id(self, project_data: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        """Create a project using native SurrealDB UUID generation."""
        try:
            # Prepare project data (no ID needed - SurrealDB will generate it)
            data = {
                "title": project_data.get("title", ""),
                "description": project_data.get("description", ""),
                "github_repo": project_data.get("github_repo"),
                "pinned": project_data.get("pinned", False),
                "docs": project_data.get("docs", []),
                "features": project_data.get("features", []),
                "data": project_data.get("data", []),
                "prd": project_data.get("prd"),
                "created_at": project_data.get("created_at", datetime.now().isoformat()),
                "updated_at": project_data.get("updated_at", datetime.now().isoformat())
            }

            # Clean None values
            cleaned_data = self._clean_none_values(data)

            # Use native UUID generation
            query = f"""
            USE NS archon DB main;
            CREATE archon_projects:uuid() CONTENT {json.dumps(cleaned_data)};
            """

            success, result = await self._execute_query(query)

            if success and result.get("result"):
                project = result["result"][0] if isinstance(result["result"], list) else result["result"]
                return True, {"record": project}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error creating project: {e}")
            return False, {"error": str(e)}

    async def get_project_with_sources(self, project_id: str) -> tuple[bool, dict[str, Any]]:
        """Get a project with its linked sources using graph traversal."""
        try:
            # Handle both full record ID and just UUID
            if not project_id.startswith("archon_projects:"):
                # If it's a plain UUID or sanitized ID, prepend table name
                project_id = f"archon_projects:{project_id}"

            query = f"""
            USE NS archon DB main;
            SELECT *,
                   ->links_to->archon_sources AS all_sources,
                   (SELECT VALUE out FROM ->links_to WHERE notes = 'technical')->archon_sources AS technical_sources,
                   (SELECT VALUE out FROM ->links_to WHERE notes = 'business')->archon_sources AS business_sources
            FROM {project_id};
            """

            success, result = await self._execute_query(query)

            if success and result.get("result"):
                project = result["result"][0] if isinstance(result["result"], list) else result["result"]
                return True, {"record": project}
            else:
                return False, {"error": f"Project {project_id} not found"}

        except Exception as e:
            logger.error(f"Error getting project with sources: {e}")
            return False, {"error": str(e)}

    async def link_project_to_source(self, project_id: str, source_id: str, notes: str = None) -> tuple[bool, dict[str, Any]]:
        """Create a relationship between a project and a source."""
        try:
            # Handle both full record ID and just UUID
            if not project_id.startswith("archon_projects:"):
                project_id = f"archon_projects:{project_id}"

            # Sources still use sanitized IDs
            if not source_id.startswith("archon_sources:"):
                source_id = self._sanitize_record_id(source_id)
                source_id = f"archon_sources:{source_id}"

            # Build relationship properties
            props = {
                "linked_at": datetime.now().isoformat(),
                "created_by": "system"
            }
            if notes:
                props["notes"] = notes  # 'technical' or 'business'

            query = f"""
            USE NS archon DB main;
            RELATE {project_id}->links_to->{source_id}
            CONTENT {json.dumps(props)};
            """

            success, result = await self._execute_query(query)

            if success:
                return True, {"relationship": result.get("result", [])}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error linking project to source: {e}")
            return False, {"error": str(e)}

    async def unlink_project_from_source(self, project_id: str, source_id: str) -> tuple[bool, dict[str, Any]]:
        """Remove a relationship between a project and a source."""
        try:
            project_id = self._sanitize_record_id(project_id)
            source_id = self._sanitize_record_id(source_id)

            query = f"""
            USE NS archon DB main;
            DELETE FROM links_to
            WHERE in = archon_projects:{project_id}
              AND out = archon_sources:{source_id};
            """

            success, result = await self._execute_query(query)

            if success:
                return True, {"message": "Relationship removed"}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error unlinking project from source: {e}")
            return False, {"error": str(e)}

    async def reorder_tasks(self, project_id: str, status: str, from_position: int) -> tuple[bool, dict[str, Any]]:
        """Reorder tasks when inserting at a specific position."""
        try:
            project_id = self._sanitize_record_id(project_id)

            query = f"""
            USE NS archon DB main;
            UPDATE archon_tasks
            SET task_order = task_order + 1
            WHERE project_id = archon_projects:{project_id}
              AND status = '{status}'
              AND task_order >= {from_position}
              AND archived != true;
            """

            success, result = await self._execute_query(query)

            if success:
                return True, {"updated": len(result.get("result", []))}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error reordering tasks: {e}")
            return False, {"error": str(e)}

    async def get_tasks_for_project(self, project_id: str, status: str = None, include_archived: bool = False) -> tuple[bool, dict[str, Any]]:
        """Get all tasks for a project with optional filtering."""
        try:
            project_id = self._sanitize_record_id(project_id)

            # Build WHERE clause
            where_clauses = [f"project_id = archon_projects:{project_id}"]

            if status:
                where_clauses.append(f"status = '{status}'")

            if not include_archived:
                where_clauses.append("(archived = false OR archived = NONE)")

            where_clause = " AND ".join(where_clauses)

            query = f"""
            USE NS archon DB main;
            SELECT * FROM archon_tasks
            WHERE {where_clause}
            ORDER BY task_order ASC, created_at ASC;
            """

            success, result = await self._execute_query(query)

            if success:
                tasks = result.get("result", [])
                return True, {"records": tasks}
            else:
                return False, result

        except Exception as e:
            logger.error(f"Error getting tasks for project: {e}")
            return False, {"error": str(e)}

    async def get_next_version_number(self, project_id: str, field_name: str) -> tuple[bool, int]:
        """Get the next version number for a project field."""
        try:
            project_id = self._sanitize_record_id(project_id)

            query = f"""
            USE NS archon DB main;
            SELECT VALUE version_number FROM archon_document_versions
            WHERE project_id = archon_projects:{project_id}
              AND field_name = '{field_name}'
            ORDER BY version_number DESC
            LIMIT 1;
            """

            success, result = await self._execute_query(query)

            if success:
                versions = result.get("result", [])
                if versions and len(versions) > 0 and versions[0] is not None:
                    return True, versions[0] + 1
                else:
                    return True, 1
            else:
                return False, 1

        except Exception as e:
            logger.error(f"Error getting next version number: {e}")
            return False, 1
