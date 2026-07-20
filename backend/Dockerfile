FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# ffmpeg: yt-dlp's audio extractor (Explore → YouTube) and the TTS wav→mp3 step.
# espeak-ng-data: phonemisation data Piper needs at synthesis time.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng-data \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

RUN mkdir -p /data/sounds

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=*"]
