"""
SurrealDB Configuration

Handles SurrealDB connection settings from environment variables.
"""

import os

from dotenv import load_dotenv

# Load environment variables
load_dotenv()


def get_surreal_config() -> dict:
    """
    Get SurrealDB configuration from environment variables.

    Returns:
        Dictionary with SurrealDB connection settings
    """
    return {
        "url": os.getenv("SURREALDB_URL", "ws://localhost:8000/rpc"),
        "namespace": os.getenv("SURREALDB_NAMESPACE", "archon"),
        "database": os.getenv("SURREALDB_DATABASE", "knowledge"),
        "username": os.getenv("SURREALDB_USER", "root"),
        "password": os.getenv("SURREALDB_PASSWORD", "root"),
    }


def get_surreal_auth() -> dict:
    """
    Get SurrealDB authentication credentials.

    Returns authentication dict for cloud or local instances.
    """
    config = get_surreal_config()

    # For cloud instances, use namespace/database scoped auth
    if "surreal.cloud" in config["url"]:
        return {
            "namespace": config["namespace"],
            "database": config["database"],
            "username": config["username"],
            "password": config["password"]
        }
    else:
        # For local instances, use simple auth
        return {
            "user": config["username"],
            "pass": config["password"]
        }
