#!/bin/bash

# Flight Path Optimizer Docker Deployment Script

set -e  # Exit on any error

echo "🚀 Flight Path Optimizer Docker Deployment"
echo "=========================================="

# Check if .env file exists
if [ ! -f .env ]; then
    echo "No .env file. Driving miles will use the free OpenStreetMap router."
    echo "For Mapbox road miles: cp .env.example .env and add your Mapbox token."
fi

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Error: Docker is not running!"
    echo "Please start Docker and try again"
    exit 1
fi

# Parse command line arguments
PROFILE=""
if [ "$1" = "production" ]; then
    PROFILE="--profile production"
    echo "🏭 Deploying in PRODUCTION mode with nginx reverse proxy"
else
    echo "🛠️  Deploying in DEVELOPMENT mode (app only)"
fi

# Stop existing containers
echo "🛑 Stopping existing containers..."
docker-compose down

# Build and start containers
echo "🔨 Building Docker image..."
docker-compose build

echo "🚀 Starting containers..."
docker-compose up -d $PROFILE

# Wait for application to be ready
echo "⏳ Waiting for application to start..."
sleep 10

# Check if application is healthy
if [ "$1" = "production" ]; then
    URL="http://localhost"
else
    URL="http://localhost:5001"
fi

if curl -f "$URL/api/config" > /dev/null 2>&1; then
    echo "✅ Application is running successfully!"
    echo "🌐 Access your application at: $URL"
    echo ""
    echo "📊 Container status:"
    docker-compose ps
    echo ""
    echo "📝 To view logs: docker-compose logs -f"
    echo "🛑 To stop: docker-compose down"
else
    echo "❌ Application failed to start properly"
    echo "📝 Check logs: docker-compose logs"
    exit 1
fi 