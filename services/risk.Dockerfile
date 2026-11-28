# Risk supervisor + owner CLI. Code is mounted read-only from the repo (see docker-compose.yml),
# so this image only carries dependencies.
FROM python:3.12-slim
WORKDIR /app
COPY requirements-risk.txt /tmp/requirements-risk.txt
RUN pip install --no-cache-dir -r /tmp/requirements-risk.txt && useradd -u 1000 -m risk
USER risk
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1
CMD ["python", "-m", "cqp.risk.supervisor"]
