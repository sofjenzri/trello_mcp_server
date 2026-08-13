FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml ./
COPY server.py ./

RUN pip install --no-cache-dir \
    "fastmcp>=3.2,<4.0" \
    "httpx>=0.27,<1.0" \
    "pydantic-settings>=2.0,<3.0"

ENV PYTHONUNBUFFERED=1
ENV PORT=8080

CMD ["python", "server.py"]
