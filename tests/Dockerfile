FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=UTC

# O fluxo do avaliador (tests/test_fluxo_do_avaliador.py) roda o script de shell que o
# README manda rodar à mão, e o script chama o produto por HTTP com curl.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /testes

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
