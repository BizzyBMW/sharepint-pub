FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && useradd --system --uid 10001 --home /app sharepint \
 && mkdir /data && chown sharepint /data
COPY main.py geo.py steder.py manage.py lekesider.py leker.json ./
COPY static ./static

USER sharepint
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s --start-interval=2s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
# En arbeidsprosess: utfordringer for passkeys ligger i minnet.
# Uten tilgangslogg: den ville skrevet IP-adresse, gruppe og handling for hvert kall. Feil logges fortsatt.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
