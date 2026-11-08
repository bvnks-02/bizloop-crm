FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg converts browser voice recordings to 16 kHz WAV for whisper.cpp
RUN apt-get -o Acquire::ForceIPv4=true -o Acquire::Retries=3 update \
    && apt-get -o Acquire::ForceIPv4=true -o Acquire::Retries=3 install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN useradd --create-home --uid 1000 bizloop \
    && mkdir -p /app/staticfiles /data/media \
    && chown -R bizloop:bizloop /app /data \
    && chmod +x docker/entrypoint.sh

USER bizloop
ENV MEDIA_ROOT=/data/media
EXPOSE 8000
ENTRYPOINT ["docker/entrypoint.sh"]
CMD ["api"]
