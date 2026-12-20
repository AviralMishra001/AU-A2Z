FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 HF_HOME=/app/.hf PIP_NO_CACHE_DIR=1
WORKDIR /app
# CPU-only torch keeps the image small
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt
# Download both models at BUILD time so startup is instant and offline-safe
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; SentenceTransformer('intfloat/multilingual-e5-small'); CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"
COPY . .
RUN useradd -m -u 1000 user && chown -R user /app
USER user
EXPOSE 7860
CMD ["sh", "-c", "uvicorn au.api:app --host 0.0.0.0 --port ${PORT:-7860}"]
