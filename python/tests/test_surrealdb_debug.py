"""
Debug SurrealDB connection and queries.
"""

import asyncio
import json

import aiohttp


async def debug_surrealdb():
    """Debug SurrealDB connection and basic operations."""

    # Connection details
    url = "http://localhost:9000/sql"
    headers = {
        "Accept": "application/json",
        "NS": "archon",
        "DB": "main"
    }
    auth = aiohttp.BasicAuth("root", "root")

    print("🔍 Testing SurrealDB connection on port 9000...")

    async with aiohttp.ClientSession() as session:
        # Test 1: Basic health check
        print("\n1. Health Check Query:")
        query = "INFO FOR DB;"

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 2: Create a simple record
        print("\n2. Create Record:")
        query = """
        CREATE documents:test1 SET
            content = 'Test document',
            created = time::now();
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 3: Select the record
        print("\n3. Select Record:")
        query = "SELECT * FROM documents:test1;"

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 4: Create with CONTENT (as our adapter does)
        print("\n4. Create with CONTENT syntax:")
        query = """
        CREATE documents:test2 CONTENT {
            "content": "Test with CONTENT",
            "metadata": {"source": "test"}
        };
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 5: Vector operations
        print("\n5. Test Vector Operations:")
        query = """
        CREATE documents:vec1 SET
            content = 'Vector test',
            embedding = [0.1, 0.2, 0.3, 0.4];
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 6: Vector similarity
        print("\n6. Vector Similarity Search:")
        query = """
        SELECT *,
               vector::similarity::cosine(embedding, [0.1, 0.2, 0.3, 0.4]) AS similarity
        FROM documents
        WHERE embedding IS NOT NULL
        ORDER BY similarity DESC
        LIMIT 5;
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 7: Create relationship
        print("\n7. Create Relationship:")
        query = """
        RELATE documents:test1->relates_to->documents:test2
        SET strength = 0.8;
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 8: Graph traversal
        print("\n8. Graph Traversal:")
        query = """
        SELECT * FROM documents:test1->relates_to;
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Test 9: Multiple statements with NS/DB
        print("\n9. Multiple Statements with USE:")
        query = """
        USE NS archon DB main;
        CREATE documents:multi1 SET content = 'Multi 1';
        CREATE documents:multi2 SET content = 'Multi 2';
        SELECT * FROM documents WHERE id IN [documents:multi1, documents:multi2];
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Full Response: {json.dumps(result, indent=2)}")

            # Parse each statement result
            for i, stmt_result in enumerate(result):
                print(f"   Statement {i+1}:")
                print(f"     Status: {stmt_result.get('status')}")
                print(f"     Result: {stmt_result.get('result')}")

        # Test 10: Clean up
        print("\n10. Cleanup:")
        query = """
        DELETE documents:test1;
        DELETE documents:test2;
        DELETE documents:vec1;
        DELETE documents:multi1;
        DELETE documents:multi2;
        """

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print("   Cleanup complete")

async def check_embeddings():
    """Check what's actually stored in documents."""

    # Connection details
    url = "http://localhost:9000/sql"
    headers = {
        "Accept": "application/json",
        "NS": "archon",
        "DB": "main"
    }
    auth = aiohttp.BasicAuth("root", "root")

    print("🔍 Checking documents with embeddings...")

    async with aiohttp.ClientSession() as session:
        # Check what documents exist
        print("\n1. All documents:")
        query = "USE NS archon DB main; SELECT * FROM documents;"

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

        # Check documents with embedding field
        print("\n2. Documents with embedding field:")
        query = "USE NS archon DB main; SELECT id, embedding FROM documents WHERE embedding IS NOT NULL;"

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

async def clear_documents():
    """Clear all documents from the database."""

    # Connection details
    url = "http://localhost:9000/sql"
    headers = {
        "Accept": "application/json",
        "NS": "archon",
        "DB": "main"
    }
    auth = aiohttp.BasicAuth("root", "root")

    print("🧽 Clearing all documents...")

    async with aiohttp.ClientSession() as session:
        query = "USE NS archon DB main; DELETE documents;"

        async with session.post(url, data=query, headers=headers, auth=auth) as resp:
            print(f"   Status: {resp.status}")
            result = await resp.json()
            print(f"   Response: {json.dumps(result, indent=2)}")

if __name__ == "__main__":
    # asyncio.run(debug_surrealdb())
    # asyncio.run(check_embeddings())
    asyncio.run(clear_documents())
