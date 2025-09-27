#!/usr/bin/env python
"""
GraphRAG Performance Benchmarking Script
Tests both PostgreSQL and SurrealDB implementations for comparison
"""

import asyncio
import time
import json
import statistics
from typing import List, Dict, Any
from datetime import datetime
import aiohttp

class GraphRAGBenchmark:
    def __init__(self, base_url: str = "http://localhost:8181"):
        self.base_url = base_url
        self.results = {
            'postgresql': {},
            'surrealdb': {},
            'comparison': {}
        }
        
    async def run_benchmark_suite(self):
        """Run complete benchmark suite."""
        print("🚀 Starting GraphRAG Benchmark Suite")
        print("=" * 50)
        
        # Test queries categorized by complexity
        test_suites = {
            'simple_vector': [
                "What is OAuth2 authentication?",
                "How to implement user login?",
                "Database connection best practices"
            ],
            'multi_entity': [
                "How do OAuth2, JWT tokens, and session management work together?",
                "Compare PostgreSQL, MongoDB, and Redis for caching strategies",
                "Explain the relationship between React, Redux, and Context API"
            ],
            'graph_traversal': [
                "Show all authentication methods and their dependencies",
                "What documents reference OAuth2 and what do they reference?",
                "Find all related topics to microservices architecture"
            ],
            'complex_reasoning': [
                "Design a complete authentication system with OAuth2, including session management, token refresh, and security considerations",
                "Analyze the trade-offs between different database architectures for a high-traffic application",
                "Create a migration plan from monolith to microservices considering all dependencies"
            ]
        }
        
        # Benchmark each implementation
        for implementation in ['postgresql', 'surrealdb']:
            print(f"\n📊 Testing {implementation.upper()} Implementation")
            print("-" * 40)
            
            for suite_name, queries in test_suites.items():
                print(f"\n  Testing {suite_name}...")
                suite_results = await self.benchmark_query_suite(
                    queries, 
                    implementation,
                    suite_name
                )
                self.results[implementation][suite_name] = suite_results
        
        # Generate comparison
        self.generate_comparison()
        
        # Save results
        self.save_results()
        
        # Print summary
        self.print_summary()
    
    async def benchmark_query_suite(
        self, 
        queries: List[str], 
        implementation: str,
        suite_name: str
    ) -> Dict[str, Any]:
        """Benchmark a suite of queries."""
        
        latencies = []
        accuracy_scores = []
        token_counts = []
        
        for query in queries:
            # Run query multiple times for statistical significance
            query_latencies = []
            
            for _ in range(3):  # 3 runs per query
                start_time = time.time()
                
                result = await self.execute_query(query, implementation)
                
                latency = (time.time() - start_time) * 1000  # Convert to ms
                query_latencies.append(latency)
                
                # Collect metrics
                if result:
                    accuracy_scores.append(self.calculate_accuracy(result))
                    token_counts.append(self.count_tokens(result))
            
            latencies.extend(query_latencies)
        
        return {
            'avg_latency_ms': statistics.mean(latencies),
            'p95_latency_ms': statistics.quantiles(latencies, n=20)[18],  # 95th percentile
            'p99_latency_ms': statistics.quantiles(latencies, n=100)[98],  # 99th percentile
            'min_latency_ms': min(latencies),
            'max_latency_ms': max(latencies),
            'avg_accuracy': statistics.mean(accuracy_scores) if accuracy_scores else 0,
            'avg_tokens': statistics.mean(token_counts) if token_counts else 0,
            'query_count': len(queries),
            'total_requests': len(queries) * 3
        }
    
    async def execute_query(self, query: str, implementation: str) -> Dict[str, Any]:
        """Execute a single query against the specified implementation."""
        
        headers = {
            'Content-Type': 'application/json',
            'X-RAG-Implementation': implementation
        }
        
        payload = {
            'query': query,
            'top_k': 5,
            'include_graph': implementation == 'surrealdb'  # Include graph data for SurrealDB
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/api/knowledge/search",
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 200:
                        return await response.json()
                    else:
                        print(f"    ⚠️  Query failed with status {response.status}")
                        return None
        except Exception as e:
            print(f"    ❌ Query execution failed: {e}")
            return None
    
    def calculate_accuracy(self, result: Dict[str, Any]) -> float:
        """Calculate accuracy score based on result quality metrics."""
        
        score = 0.0
        
        # Check if results exist
        if 'documents' in result and len(result['documents']) > 0:
            score += 0.3
        
        # Check similarity scores
        if 'documents' in result:
            similarities = [doc.get('similarity', 0) for doc in result['documents']]
            if similarities:
                avg_similarity = statistics.mean(similarities)
                score += min(avg_similarity, 0.4)  # Cap at 0.4
        
        # Check for graph relationships (GraphRAG bonus)
        if 'relationships' in result and len(result.get('relationships', [])) > 0:
            score += 0.2
        
        # Check for community context (GraphRAG bonus)
        if 'community_context' in result and result['community_context']:
            score += 0.1
        
        return min(score, 1.0)  # Cap at 1.0
    
    def count_tokens(self, result: Dict[str, Any]) -> int:
        """Estimate token count in results."""
        
        if not result:
            return 0
        
        # Simple estimation: ~4 characters per token
        total_chars = 0
        
        if 'documents' in result:
            for doc in result['documents']:
                total_chars += len(doc.get('content', ''))
        
        if 'relationships' in result:
            total_chars += len(json.dumps(result['relationships']))
        
        return total_chars // 4
    
    def generate_comparison(self):
        """Generate comparative analysis."""
        
        for suite_name in self.results['postgresql'].keys():
            pg_results = self.results['postgresql'][suite_name]
            surreal_results = self.results['surrealdb'][suite_name]
            
            self.results['comparison'][suite_name] = {
                'latency_improvement': (
                    (pg_results['avg_latency_ms'] - surreal_results['avg_latency_ms']) 
                    / pg_results['avg_latency_ms'] * 100
                ),
                'accuracy_improvement': (
                    (surreal_results['avg_accuracy'] - pg_results['avg_accuracy']) 
                    / pg_results['avg_accuracy'] * 100
                    if pg_results['avg_accuracy'] > 0 else 0
                ),
                'token_efficiency': (
                    (pg_results['avg_tokens'] - surreal_results['avg_tokens']) 
                    / pg_results['avg_tokens'] * 100
                    if pg_results['avg_tokens'] > 0 else 0
                )
            }
    
    def save_results(self):
        """Save benchmark results to file."""
        
        filename = f"benchmark_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        with open(filename, 'w') as f:
            json.dump(self.results, f, indent=2)
        
        print(f"\n💾 Results saved to {filename}")
    
    def print_summary(self):
        """Print benchmark summary."""
        
        print("\n" + "=" * 50)
        print("📈 BENCHMARK SUMMARY")
        print("=" * 50)
        
        for suite_name in self.results['comparison'].keys():
            comp = self.results['comparison'][suite_name]
            pg = self.results['postgresql'][suite_name]
            surreal = self.results['surrealdb'][suite_name]
            
            print(f"\n📊 {suite_name.upper()}")
            print("-" * 40)
            
            # Latency comparison
            print(f"⏱️  Latency:")
            print(f"   PostgreSQL: {pg['avg_latency_ms']:.2f}ms (avg)")
            print(f"   SurrealDB:  {surreal['avg_latency_ms']:.2f}ms (avg)")
            
            if comp['latency_improvement'] > 0:
                print(f"   ✅ {comp['latency_improvement']:.1f}% faster with GraphRAG")
            else:
                print(f"   ⚠️  {abs(comp['latency_improvement']):.1f}% slower with GraphRAG")
            
            # Accuracy comparison
            print(f"\n🎯 Accuracy:")
            print(f"   PostgreSQL: {pg['avg_accuracy']:.2%}")
            print(f"   SurrealDB:  {surreal['avg_accuracy']:.2%}")
            
            if comp['accuracy_improvement'] > 0:
                print(f"   ✅ {comp['accuracy_improvement']:.1f}% more accurate with GraphRAG")
            else:
                print(f"   ⚠️  {abs(comp['accuracy_improvement']):.1f}% less accurate with GraphRAG")
            
            # Token efficiency
            print(f"\n📝 Token Efficiency:")
            print(f"   PostgreSQL: {pg['avg_tokens']:.0f} tokens")
            print(f"   SurrealDB:  {surreal['avg_tokens']:.0f} tokens")
            
            if comp['token_efficiency'] > 0:
                print(f"   ✅ {comp['token_efficiency']:.1f}% fewer tokens with GraphRAG")
            else:
                print(f"   ⚠️  {abs(comp['token_efficiency']):.1f}% more tokens with GraphRAG")
        
        print("\n" + "=" * 50)
        print("✅ Benchmark Complete!")
        print("=" * 50)

async def main():
    """Main benchmark execution."""
    
    benchmark = GraphRAGBenchmark()
    
    print("🔍 GraphRAG Performance Benchmark Tool")
    print("This will test both PostgreSQL and SurrealDB implementations")
    print("Ensure both services are running on port 8181")
    print()
    
    input("Press Enter to start benchmark...")
    
    await benchmark.run_benchmark_suite()

if __name__ == "__main__":
    asyncio.run(main()