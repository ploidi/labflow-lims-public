FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY django_lims/requirements.txt /tmp/django-requirements.txt
RUN pip install --no-cache-dir -r /tmp/django-requirements.txt \
    && useradd --create-home --uid 10001 labflow \
    && chown labflow:labflow /app
COPY manage.py .
COPY django_lims django_lims
COPY lab lab
USER labflow
EXPOSE 8080
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py setup_lims_roles && exec python manage.py runserver 0.0.0.0:8080 --noreload"]
