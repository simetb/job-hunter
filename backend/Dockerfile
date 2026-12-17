FROM python:3.13-slim
WORKDIR /app
# HOME and the font cache go to /tmp because the container is read-only.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp XDG_CACHE_HOME=/tmp
# Pango, which WeasyPrint uses to lay out generated CVs. The fonts ship with the app.
RUN apt-get update \
  && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
  && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
# A single process: state is protected by an in-memory lock.
CMD ["uvicorn", "--factory", "app.main:from_env", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
