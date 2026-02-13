# 🚀 RunPod Deployment Guide - HTI RAG Backend

## Overview

This guide will help you deploy the HTI RAG Backend on RunPod with GPU support (RTX 3090 or A5000).

**Specifications:**
- **GPU**: RTX 3090 or A5000
- **RAM**: 32GB
- **CPU**: 8 cores
- **Storage**: 200GB+ recommended

---

## 📋 Prerequisites

1. RunPod account: https://www.runpod.io/
2. Docker Hub account (for image hosting)
3. Your backend code ready
4. Model file (Mistral 7B GGUF)

---

## 🎯 Deployment Methods

### Method 1: Docker Compose (Recommended for Testing)
### Method 2: RunPod Template (Recommended for Production)
### Method 3: Kubernetes YAML (Advanced)

---

## Method 1: Docker Compose Deployment

### Step 1: Build Docker Image

```bash
cd Backend

# Build the image
docker build -t hti-rag-backend:latest .

# Test locally (if you have GPU)
docker-compose up
```

### Step 2: Push to Docker Hub

```bash
# Login to Docker Hub
docker login

# Tag the image
docker tag hti-rag-backend:latest your-dockerhub-username/hti-rag-backend:latest

# Push
docker push your-dockerhub-username/hti-rag-backend:latest
```

### Step 3: Deploy on RunPod

1. **Go to RunPod Console**: https://www.runpod.io/console/pods
2. **Click "Deploy"**
3. **Select GPU**:
   - RTX 3090 (24GB VRAM) or
   - RTX A5000 (24GB VRAM)
4. **Configure Pod**:
   - **Container Image**: `your-dockerhub-username/hti-rag-backend:latest`
   - **Container Disk**: 50GB
   - **Volume Disk**: 150GB
   - **Expose HTTP Ports**: `8000`
   - **Expose TCP Ports**: `5432` (for PostgreSQL)

5. **Environment Variables**:
   ```
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=hti_rag_db
   DB_USER=postgres
   DB_PASSWORD=your_secure_password
   JWT_SECRET_KEY=your_jwt_secret_key
   GOOGLE_API_KEY=your_google_api_key (optional)
   GOOGLE_CSE_ID=your_google_cse_id (optional)
   CUDA_VISIBLE_DEVICES=0
   ```

6. **Click "Deploy"**

---

## Method 2: RunPod Template (Production)

### Step 1: Create RunPod Template

1. **Go to Templates**: https://www.runpod.io/console/templates
2. **Click "New Template"**
3. **Fill in details**:

```yaml
Template Name: HTI RAG Backend
Container Image: your-dockerhub-username/hti-rag-backend:latest
Docker Command: python app.py

Container Disk: 50 GB
Volume Path: /app/data

Expose HTTP Ports: 8000
Expose TCP Ports: 5432

Environment Variables:
  DB_HOST: localhost
  DB_PORT: 5432
  DB_NAME: hti_rag_db
  DB_USER: postgres
  DB_PASSWORD: {{DB_PASSWORD}}
  JWT_SECRET_KEY: {{JWT_SECRET_KEY}}
  GOOGLE_API_KEY: {{GOOGLE_API_KEY}}
  GOOGLE_CSE_ID: {{GOOGLE_CSE_ID}}
  CUDA_VISIBLE_DEVICES: 0
```

4. **Save Template**

### Step 2: Deploy from Template

1. **Go to Pods**
2. **Click "Deploy"**
3. **Select your template**
4. **Choose GPU**: RTX 3090 or A5000
5. **Set environment variables**
6. **Deploy**

---

## Method 3: Kubernetes YAML (Advanced)

### Step 1: Prepare Secrets

Create `secrets.yaml`:
```yaml
apiVersion: v1
kind: Secret
metadata:
  name: hti-secrets
type: Opaque
stringData:
  db-user: "postgres"
  db-password: "YOUR_SECURE_PASSWORD"
  jwt-secret: "YOUR_JWT_SECRET"
  google-api-key: "YOUR_GOOGLE_API_KEY"
  google-cse-id: "YOUR_GOOGLE_CSE_ID"
```

### Step 2: Apply Configuration

```bash
# Apply secrets
kubectl apply -f secrets.yaml

# Apply deployment
kubectl apply -f runpod-deployment.yaml

# Check status
kubectl get pods
kubectl get services
```

### Step 3: Access Service

```bash
# Get external IP
kubectl get service hti-backend-service

# Access at: http://<EXTERNAL-IP>
```

---

## 📦 File Structure

```
Backend/
├── Dockerfile                  # Docker image definition
├── docker-compose.yml          # Local testing with Docker Compose
├── runpod-deployment.yaml      # Kubernetes deployment config
├── .dockerignore              # Files to exclude from build
├── requirements.txt           # Python dependencies
├── app.py                     # Main application
├── models/                    # LLM model files
│   └── mistral-7b.gguf       # Download separately
├── data/                      # ChromaDB data
├── uploads/                   # User uploads
└── logs/                      # Application logs
```

---

## 🔧 Configuration

### GPU Settings

The Dockerfile automatically configures:
- CUDA 12.1
- cuDNN 8
- PyTorch with CUDA support
- llama-cpp-python with GPU acceleration

### Memory Allocation

**RTX 3090 / A5000 (24GB VRAM):**
- Model: ~8GB
- Embeddings: ~2GB
- Context: ~4GB
- Available: ~10GB for inference

**System RAM (32GB):**
- PostgreSQL: 2GB
- ChromaDB: 4GB
- Python: 4GB
- OS: 4GB
- Available: ~18GB

### CPU Allocation

**8 cores:**
- API Server: 2 cores
- LLM Inference: 4 cores
- Database: 1 core
- System: 1 core

---

## 🧪 Testing Deployment

### 1. Health Check

```bash
curl http://your-runpod-url:8000/health
```

Expected response:
```json
{
  "status": "healthy",
  "gpu": "available",
  "model": "loaded"
}
```

### 2. Test Query

```bash
curl -X POST http://your-runpod-url:8000/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -d '{
    "query": "What is AI?",
    "session_id": "test-session",
    "mode": "normal"
  }'
```

### 3. Check GPU Usage

```bash
# SSH into RunPod pod
nvidia-smi

# Should show GPU utilization
```

---

## 📊 Resource Usage

### Expected Usage

| Resource | Idle | Light Load | Heavy Load |
|----------|------|------------|------------|
| **GPU VRAM** | 8GB | 12GB | 18GB |
| **RAM** | 10GB | 16GB | 24GB |
| **CPU** | 10% | 40% | 70% |
| **Disk I/O** | Low | Medium | High |

### Monitoring

```bash
# GPU
nvidia-smi -l 1

# CPU & RAM
htop

# Disk
df -h
```

---

## 💰 Cost Estimation

### RunPod Pricing (as of 2026)

| GPU | On-Demand | Spot | Monthly (On-Demand) |
|-----|-----------|------|---------------------|
| **RTX 3090** | $0.34/hr | $0.17/hr | ~$245 |
| **RTX A5000** | $0.44/hr | $0.22/hr | ~$317 |

**Recommendation**: Use **Spot instances** for 50% savings

### Cost Optimization

1. **Use Spot Instances**: 50% cheaper
2. **Auto-shutdown**: When idle > 30 min
3. **Scale down**: During low traffic
4. **Use smaller GPU**: RTX 3090 vs A5000

---

## 🔒 Security

### 1. Secure Environment Variables

Never hardcode secrets in Dockerfile or YAML:
```yaml
# ❌ Bad
ENV JWT_SECRET_KEY=my_secret_key

# ✅ Good
ENV JWT_SECRET_KEY=${JWT_SECRET_KEY}
```

### 2. Use Secrets Management

```bash
# Create secret
kubectl create secret generic hti-secrets \
  --from-literal=db-password=your_password \
  --from-literal=jwt-secret=your_jwt_secret
```

### 3. Restrict Network Access

- Use RunPod's firewall
- Whitelist IP addresses
- Use VPN for admin access

### 4. Enable HTTPS

```yaml
# In runpod-deployment.yaml
annotations:
  cert-manager.io/cluster-issuer: letsencrypt-prod
```

---

## 🐛 Troubleshooting

### Issue 1: Out of Memory (OOM)

**Symptoms**: Pod crashes, "Killed" message

**Solutions**:
```bash
# Reduce model context window
# In generator.py
self.max_context_window = 4096  # Instead of 8192

# Or use smaller model
# mistral-7b-instruct-v0.2.Q4_K_M.gguf (4GB)
```

### Issue 2: GPU Not Detected

**Check**:
```bash
# In pod terminal
nvidia-smi

# If not found, check Docker runtime
docker run --gpus all nvidia/cuda:12.1.0-base-ubuntu22.04 nvidia-smi
```

**Solution**:
- Ensure RunPod pod has GPU enabled
- Check `CUDA_VISIBLE_DEVICES=0` is set

### Issue 3: Slow Inference

**Symptoms**: Queries take > 30 seconds

**Solutions**:
```bash
# Check GPU usage
nvidia-smi

# Reduce n_results
# In routes.py
n_results=5  # Instead of 10

# Use GPU acceleration
# Ensure llama-cpp-python is built with CUDA
```

### Issue 4: Database Connection Failed

**Check**:
```bash
# Test PostgreSQL
psql -h localhost -U postgres -d hti_rag_db

# Check environment variables
echo $DB_HOST
echo $DB_PORT
```

**Solution**:
- Ensure PostgreSQL container is running
- Check `DB_HOST=localhost` (not `postgres` in single pod)

---

## 📈 Scaling

### Horizontal Scaling

```yaml
# In runpod-deployment.yaml
apiVersion: apps/v1
kind: Deployment
spec:
  replicas: 3  # Run 3 instances
```

### Load Balancing

```yaml
apiVersion: v1
kind: Service
spec:
  type: LoadBalancer
  sessionAffinity: ClientIP  # Sticky sessions
```

---

## 🔄 Updates & Rollbacks

### Update Deployment

```bash
# Build new image
docker build -t your-dockerhub-username/hti-rag-backend:v2 .
docker push your-dockerhub-username/hti-rag-backend:v2

# Update deployment
kubectl set image deployment/hti-rag-backend \
  hti-backend=your-dockerhub-username/hti-rag-backend:v2
```

### Rollback

```bash
# Rollback to previous version
kubectl rollout undo deployment/hti-rag-backend

# Check rollout status
kubectl rollout status deployment/hti-rag-backend
```

---

## ✅ Deployment Checklist

- [ ] Docker image built and tested locally
- [ ] Image pushed to Docker Hub
- [ ] Model file downloaded and placed in `/models`
- [ ] Environment variables configured
- [ ] Secrets created (passwords, API keys)
- [ ] RunPod pod created with correct GPU
- [ ] Health check passes
- [ ] Test query successful
- [ ] GPU utilization verified
- [ ] Database connected
- [ ] Monitoring set up
- [ ] Backups configured

---

## 📚 Additional Resources

- **RunPod Docs**: https://docs.runpod.io/
- **Docker Docs**: https://docs.docker.com/
- **Kubernetes Docs**: https://kubernetes.io/docs/
- **CUDA Docs**: https://docs.nvidia.com/cuda/

---

## 🆘 Support

If you encounter issues:

1. **Check logs**:
   ```bash
   kubectl logs -f pod/hti-rag-backend
   ```

2. **SSH into pod**:
   ```bash
   runpod ssh pod-id
   ```

3. **Check RunPod status**: https://status.runpod.io/

---

*Deployment Time: ~30 minutes*
*Difficulty: Intermediate*
*Cost: ~$0.17-0.44/hour (Spot pricing)*
