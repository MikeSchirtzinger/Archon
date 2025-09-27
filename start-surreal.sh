#!/bin/bash

# Archon-Surreal Startup Script
# This script starts the complete SurrealDB-based Archon stack

echo "🚀 Starting Archon-Surreal Stack..."
echo "================================================"
echo "This stack runs on the following ports:"
echo "  - SurrealDB:    http://localhost:9000"
echo "  - API Server:   http://localhost:9181"
echo "  - MCP Server:   http://localhost:9051"
echo "  - Agents:       http://localhost:9052"
echo "  - Web UI:       http://localhost:9737"
echo "================================================"

# Check if .env.surreal exists, if not copy from example
if [ ! -f .env.surreal ]; then
    echo "⚠️  .env.surreal not found. Creating from template..."
    cp .env.surreal.example .env.surreal 2>/dev/null || echo "Please configure .env.surreal"
fi

# Export environment variables from .env.surreal
export $(cat .env.surreal | grep -v '^#' | xargs)

# Create data directory for SurrealDB if it doesn't exist
mkdir -p surreal-data

# Stop any existing containers
echo "🛑 Stopping any existing Archon-Surreal containers..."
docker-compose -f docker-compose.surreal.yml -p archon-surreal down

# Build and start the stack
echo "🔨 Building Docker images..."
docker-compose -f docker-compose.surreal.yml -p archon-surreal build

echo "🚀 Starting services..."
docker-compose -f docker-compose.surreal.yml -p archon-surreal up -d

# Wait for SurrealDB to be ready
echo "⏳ Waiting for SurrealDB to be ready..."
sleep 5

# Check if services are running
echo "✅ Checking service status..."
docker-compose -f docker-compose.surreal.yml -p archon-surreal ps

echo ""
echo "================================================"
echo "✨ Archon-Surreal Stack is starting up!"
echo "================================================"
echo "Access the services at:"
echo "  📊 SurrealDB Admin: http://localhost:9000"
echo "  🌐 Web UI:          http://localhost:9737"
echo "  🔌 API Server:      http://localhost:9181"
echo "  🤖 MCP Server:      http://localhost:9051"
echo ""
echo "View logs with: docker-compose -f docker-compose.surreal.yml -p archon-surreal logs -f"
echo "Stop with:      docker-compose -f docker-compose.surreal.yml -p archon-surreal down"
echo "================================================"