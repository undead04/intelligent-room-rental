FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MODELS_CACHE_DIR=/app/models_cache \
    HF_HOME=/app/models_cache \
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=2

# Gói hệ thống tối thiểu (nginx gateway + curl health check + CA SSL cho Supabase)
RUN apt-get update && apt-get install -y --no-install-recommends \
        nginx \
        ca-certificates \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Tạo user non-root UID 1000 chạy dịch vụ an toàn trong container
RUN useradd -m -u 1000 user

WORKDIR /app

# 1. Môi trường ảo cho Backend (cài torch bản CPU-only trước để giảm ~2.5 GB CUDA)
COPY backend/requirements.txt /tmp/backend-requirements.txt
RUN python -m venv /opt/venv-backend \
    && /opt/venv-backend/bin/pip install --upgrade pip \
    && /opt/venv-backend/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && /opt/venv-backend/bin/pip install -r /tmp/backend-requirements.txt \
        --extra-index-url https://download.pytorch.org/whl/cpu \
    && rm -f /tmp/backend-requirements.txt

# 2. Môi trường ảo cho AI Agent (tách riêng tránh xung đột dependency)
RUN python -m venv /opt/venv-agent \
    && /opt/venv-agent/bin/pip install --upgrade pip \
    && /opt/venv-agent/bin/pip install \
        "fastapi>=0.115.0" \
        "httpx>=0.28.0" \
        "langchain>=0.3.0" \
        "langchain-openai>=0.2.0" \
        "langgraph>=0.2.0" \
        "pydantic>=2.7.0" \
        "python-dotenv>=1.0.0" \
        "pyyaml>=6.0.0" \
        "uvicorn>=0.30.0"

# 3. Tải sẵn mô hình embedding intfloat/multilingual-e5-base vào /app/models_cache ngay lúc build
RUN mkdir -p /app/models_cache \
    && /opt/venv-backend/bin/python -c \
        "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-base', cache_folder='/app/models_cache')"

# 4. Copy mã nguồn hai dịch vụ và cấu hình Nginx / entrypoint
COPY backend /app/backend
COPY ai-agent /app/ai-agent
COPY nginx.conf /app/nginx.conf
COPY start.sh /app/start.sh

# Đảm bảo script có LF line endings, quyền thực thi và quyền ghi cho UID 1000
RUN sed -i 's/\r$//' /app/start.sh \
    && chmod +x /app/start.sh \
    && mkdir -p /app/ai-agent/data /app/ai-agent/traces /app/backend/data \
    && chown -R user:user /app

USER user

EXPOSE 7860

CMD ["/app/start.sh"]
