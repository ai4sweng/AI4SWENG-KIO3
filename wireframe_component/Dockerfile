FROM python:3.11-slim 

# Prevent Python from writing .pyc files and enable unbuffered stdout/stderr
# so that container logs appear immediately (important for Docker).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY data/ data/
COPY pyproject.toml .

RUN pip install --no-cache-dir -e .

RUN mkdir -p output

EXPOSE 8000

CMD ["uvicorn", "ai4sweng_wireplanner.api:app", "--host", "0.0.0.0", "--port", "8000"]
