# RunPod Dockerfile for HTI RAG Backend
# Optimized for RTX 3090 / A5000 with CUDA support using RunPod Pytorch image

FROM runpod/pytorch:2.4.0-py3.11-cuda12.4.1-dev

# Set environment variables
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

# Install additional system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    cmake \
    libpq-dev \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first (for better caching)
COPY requirements.txt .

# Upgrade pip and install build dependencies
RUN pip install --upgrade pip setuptools wheel

# Install llama-cpp-python with CUDA support
# The base image already has CUDA and PyTorch 2.4.0
ENV CMAKE_ARGS="-DLLAMA_CUBLAS=on"
ENV FORCE_CMAKE=1
RUN pip install llama-cpp-python==0.2.84 --force-reinstall --no-cache-dir

# Install other requirements
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p /app/models /app/data /app/uploads /app/logs

# Expose port (RunPod default/preferred)
EXPOSE 8000

# Health check (aligned with default APP_PORT in app.py)
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run the application
CMD ["python", "app.py"]
