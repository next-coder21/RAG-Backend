#!/bin/bash

# HTI RAG Backend - RunPod Deployment Script
# This script automates the deployment process

set -e  # Exit on error

echo "🚀 HTI RAG Backend - RunPod Deployment"
echo "======================================"
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
DOCKER_USERNAME=""
IMAGE_NAME="hti-rag-backend"
IMAGE_TAG="latest"

# Functions
print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

# Step 1: Check prerequisites
echo "Step 1: Checking prerequisites..."
if ! command -v docker &> /dev/null; then
    print_error "Docker is not installed"
    exit 1
fi
print_success "Docker found"

if ! command -v docker-compose &> /dev/null; then
    print_warning "Docker Compose not found (optional)"
fi

# Step 2: Get Docker Hub username
echo ""
echo "Step 2: Docker Hub Configuration"
read -p "Enter your Docker Hub username: " DOCKER_USERNAME

if [ -z "$DOCKER_USERNAME" ]; then
    print_error "Docker Hub username is required"
    exit 1
fi

FULL_IMAGE_NAME="$DOCKER_USERNAME/$IMAGE_NAME:$IMAGE_TAG"
print_success "Image will be: $FULL_IMAGE_NAME"

# Step 3: Build Docker image
echo ""
echo "Step 3: Building Docker image..."
echo "This may take 10-15 minutes..."

docker build -t $FULL_IMAGE_NAME . || {
    print_error "Docker build failed"
    exit 1
}
print_success "Docker image built successfully"

# Step 4: Test image locally (optional)
echo ""
read -p "Do you want to test the image locally? (y/n): " TEST_LOCAL

if [ "$TEST_LOCAL" = "y" ]; then
    echo "Testing image locally..."
    docker run --rm -p 8000:8000 $FULL_IMAGE_NAME &
    DOCKER_PID=$!
    
    echo "Waiting for server to start..."
    sleep 10
    
    # Test health endpoint
    if curl -f http://localhost:8000/health &> /dev/null; then
        print_success "Local test passed"
    else
        print_warning "Health check failed (may be normal if DB not configured)"
    fi
    
    # Stop container
    kill $DOCKER_PID 2>/dev/null || true
fi

# Step 5: Login to Docker Hub
echo ""
echo "Step 5: Logging in to Docker Hub..."
docker login || {
    print_error "Docker login failed"
    exit 1
}
print_success "Logged in to Docker Hub"

# Step 6: Push image
echo ""
echo "Step 6: Pushing image to Docker Hub..."
echo "This may take 5-10 minutes..."

docker push $FULL_IMAGE_NAME || {
    print_error "Docker push failed"
    exit 1
}
print_success "Image pushed successfully"

# Step 7: Generate RunPod configuration
echo ""
echo "Step 7: Generating RunPod configuration..."

cat > runpod-config.txt << EOF
====================================
RunPod Configuration
====================================

Container Image: $FULL_IMAGE_NAME

GPU: RTX 3090 or A5000
RAM: 32GB
CPU: 8 cores
Container Disk: 50GB
Volume Disk: 150GB

Expose HTTP Ports: 8000
Expose TCP Ports: 5432

Environment Variables:
  DB_HOST=localhost
  DB_PORT=5432
  DB_NAME=hti_rag_db
  DB_USER=postgres
  DB_PASSWORD=<YOUR_SECURE_PASSWORD>
  JWT_SECRET_KEY=<YOUR_JWT_SECRET>
  GOOGLE_API_KEY=<YOUR_GOOGLE_API_KEY>
  GOOGLE_CSE_ID=<YOUR_GOOGLE_CSE_ID>
  CUDA_VISIBLE_DEVICES=0

Volume Mount: /app/data

====================================
Next Steps:
====================================

1. Go to: https://www.runpod.io/console/pods
2. Click "Deploy"
3. Select GPU: RTX 3090 or A5000
4. Use the configuration above
5. Set your environment variables
6. Click "Deploy"

====================================
EOF

print_success "Configuration saved to runpod-config.txt"

# Step 8: Summary
echo ""
echo "======================================"
echo "🎉 Deployment Preparation Complete!"
echo "======================================"
echo ""
echo "Docker Image: $FULL_IMAGE_NAME"
echo "Configuration: runpod-config.txt"
echo ""
echo "Next Steps:"
echo "1. Go to https://www.runpod.io/console/pods"
echo "2. Click 'Deploy'"
echo "3. Use configuration from runpod-config.txt"
echo "4. Set your environment variables"
echo "5. Deploy and test!"
echo ""
print_success "Ready for RunPod deployment!"
