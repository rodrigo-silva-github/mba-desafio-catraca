FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/srv/app \
    TZ=America/Sao_Paulo

WORKDIR /srv/app

# As dependências são a única coisa que vive na imagem: o código é montado do
# checkout em tempo de execução (ver compose.yaml), o que faz o rebuild de uma
# onda paralela ser barato.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "catraca.main:app", "--host", "0.0.0.0", "--port", "8000"]
