#!/bin/bash

# E-Commerce API - Quick Start Script
# This script will set up and start the application with Docker

set -e  # Exit on error

echo "🚀 E-Commerce API - Quick Start"
echo "================================"
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Docker is not installed. Please install Docker first.${NC}"
    echo "Visit: https://docs.docker.com/get-docker/"
    exit 1
fi

# Check if Docker Compose is installed
if ! command -v docker-compose &> /dev/null; then
    echo -e "${RED}❌ Docker Compose is not installed. Please install Docker Compose first.${NC}"
    echo "Visit: https://docs.docker.com/compose/install/"
    exit 1
fi

echo -e "${GREEN}✅ Docker and Docker Compose are installed${NC}"
echo ""

# Check if .env file exists
if [ ! -f .env ]; then
    echo -e "${YELLOW}⚠️  .env file not found. Copying from .env.example...${NC}"
    cp .env.example .env
    echo -e "${GREEN}✅ .env file created${NC}"
    echo -e "${YELLOW}📝 Please update .env with your configuration (especially SECRET_KEY and Stripe keys)${NC}"
    echo ""
fi

# Stop any running containers
echo -e "${BLUE}🛑 Stopping any running containers...${NC}"
docker-compose down > /dev/null 2>&1 || true
echo ""

# Build and start services
echo -e "${BLUE}🏗️  Building Docker images...${NC}"
docker-compose build --no-cache

echo ""
echo -e "${BLUE}🚀 Starting services...${NC}"
docker-compose up -d

echo ""
echo -e "${BLUE}⏳ Waiting for services to be ready...${NC}"
sleep 10

# Check if services are running
echo ""
echo -e "${BLUE}📊 Service Status:${NC}"
docker-compose ps

# Run database migrations
echo ""
echo -e "${BLUE}🗄️  Running database migrations...${NC}"
docker-compose exec -T app alembic upgrade head

# Check API health
echo ""
echo -e "${BLUE}🏥 Checking API health...${NC}"
sleep 2
HEALTH_CHECK=$(curl -s http://localhost:8000/health | grep -o '"status":"healthy"' || echo "")

if [ -n "$HEALTH_CHECK" ]; then
    echo -e "${GREEN}✅ API is healthy!${NC}"
else
    echo -e "${RED}❌ API health check failed${NC}"
    echo "Check logs with: docker-compose logs app"
fi

# Display logs
echo ""
echo -e "${BLUE}📋 Recent logs:${NC}"
docker-compose logs --tail=20 app

# Final instructions
echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}✅ Setup Complete!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "${BLUE}📚 Access the application:${NC}"
echo ""
echo "  🌐 API Documentation:  http://localhost:8000/docs"
echo "  📖 ReDoc:              http://localhost:8000/redoc"
echo "  ❤️  Health Check:       http://localhost:8000/health"
echo ""
echo -e "${BLUE}📋 Useful commands:${NC}"
echo ""
echo "  View logs:           docker-compose logs -f app"
echo "  Stop services:       docker-compose down"
echo "  Restart services:    docker-compose restart"
echo "  Run tests:           docker-compose exec app pytest -v"
echo "  Access database:     docker-compose exec postgres psql -U postgres -d ecommerce_db"
echo "  Access app shell:    docker-compose exec app bash"
echo ""
echo -e "${BLUE}🧪 Test the API:${NC}"
echo ""
echo "  # Register a user"
echo '  curl -X POST http://localhost:8000/api/v1/auth/register \'
echo '    -H "Content-Type: application/json" \'
echo '    -d '\''{"email":"test@example.com","full_name":"Test User","password":"testpass123"}'\'''
echo ""
echo "  # Login"
echo '  curl -X POST http://localhost:8000/api/v1/auth/login \'
echo '    -H "Content-Type: application/json" \'
echo '    -d '\''{"email":"test@example.com","password":"testpass123"}'\'''
echo ""
echo -e "${YELLOW}📖 For more information, see:${NC}"
echo "  - README.md"
echo "  - SETUP.md"
echo "  - PHASE1_SUMMARY.md"
echo ""
echo -e "${GREEN}Happy coding! 🎉${NC}"
