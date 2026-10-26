FROM python:3.12-slim
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt
COPY server server
COPY refresh.py cluster.py skill_clusters.py yt_evidence.py textmatch.py newstags.py ./
COPY jobs jobs
COPY page/brief.txt page/brief.txt
COPY data/skill_clusters data/skill_clusters
COPY data/press data/press
COPY data/schemes data/schemes
COPY data/calendar data/calendar
ENV PYTHONUNBUFFERED=1
WORKDIR /app/server
CMD gunicorn app:app --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 150
