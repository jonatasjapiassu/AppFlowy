FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN DEBUG=1 python manage.py collectstatic --noinput && useradd --no-create-home app
USER app
EXPOSE 8000
CMD ["gunicorn", "plataforma.wsgi", "--bind", "0.0.0.0:8000", "--workers", "3"]
