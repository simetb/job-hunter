FROM python:3.13-slim
WORKDIR /app
# HOME y la caché de fuentes van a /tmp porque el contenedor es de solo lectura.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp XDG_CACHE_HOME=/tmp
# Pango, con el que WeasyPrint maqueta los CV generados. Las tipografías van con la aplicación.
RUN apt-get update \
  && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
  && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
# Un solo proceso: el estado se protege con un lock en memoria.
CMD ["uvicorn", "--factory", "app.main:desde_entorno", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
