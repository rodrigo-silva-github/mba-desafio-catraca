"""Templates, filtros de apresentação e o envelope comum das páginas."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.templating import Jinja2Templates

from .config import CONFIG

PASTA_DE_TEMPLATES = Path(__file__).parent / "templates"
PASTA_DE_ESTATICOS = Path(__file__).parent / "static"

templates = Jinja2Templates(directory=str(PASTA_DE_TEMPLATES))


def fuso() -> ZoneInfo:
    try:
        return ZoneInfo(CONFIG.fuso)
    except Exception:  # fuso ausente na imagem: não é motivo para derrubar a página
        return ZoneInfo("UTC")


def _no_fuso(valor: datetime | None) -> datetime | None:
    if valor is None:
        return None
    if valor.tzinfo is None:
        valor = valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(fuso())


def moeda(centavos: int | None) -> str:
    """R$ 350,00 — o formato que o fluxo do avaliador confere."""
    if centavos is None:
        return "R$ 0,00"
    return "R$ " + f"{centavos / 100:,.2f}".replace(",", "\u0001").replace(".", ",").replace("\u0001", ".")


def data_hora(valor: datetime | None) -> str:
    convertido = _no_fuso(valor)
    return convertido.strftime("%d/%m/%Y %H:%M") if convertido else "—"


def data(valor: datetime | None) -> str:
    convertido = _no_fuso(valor)
    return convertido.strftime("%d/%m/%Y") if convertido else "—"


def para_datetime_local(valor: datetime | None) -> str:
    """Valor para <input type="datetime-local">."""
    convertido = _no_fuso(valor)
    return convertido.strftime("%Y-%m-%dT%H:%M") if convertido else ""


# ------------------------------------------------- leitura de formulários
# Vêm do alicerce porque TODA feature que tem formulário precisa do mesmo rigor:
# nada de "150" virar 150 centavos por acidente.


def ler_data_hora(valor: str | None) -> datetime | None:
    """Converte 'AAAA-MM-DDTHH:MM' (hora local do produto) num instante UTC.

    O instante é guardado sempre em UTC; o fuso serve só para ler e para exibir.
    Devolve None quando o campo está vazio ou malformado — quem valida é o serviço.
    """
    texto = (valor or "").strip()
    if not texto:
        return None
    try:
        lido = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if lido.tzinfo is None:
        lido = lido.replace(tzinfo=fuso())
    return lido.astimezone(timezone.utc)


def ler_inteiro(valor: str | None) -> int | None:
    texto = (valor or "").strip()
    if not texto:
        return None
    try:
        return int(texto)
    except ValueError:
        return None


def ler_centavos(valor: str | None) -> int | None:
    """'150', '150,00' e '150.00' viram 15000 centavos. Vazio/malformado vira None."""
    texto = (valor or "").strip().replace("R$", "").strip()
    if not texto:
        return None
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return round(float(texto) * 100)
    except ValueError:
        return None



templates.env.filters["moeda"] = moeda
templates.env.filters["data_hora"] = data_hora
templates.env.filters["data"] = data
templates.env.filters["para_datetime_local"] = para_datetime_local


def pagina(
    request: Request,
    nome: str,
    contexto: dict | None = None,
    status_code: int = 200,
):
    """Renderiza uma página já com o envelope comum (usuário da sessão, mensagens).

    `status_code` existe porque nem toda página é sucesso: a recusa de R13 e o
    "não encontrado" são respostas 403 e 404 com corpo HTML, não 200 com cara de erro.
    """
    from .dominio.estados import ROTULO_DO_EVENTO, ROTULO_DO_INGRESSO

    dados = {
        "request": request,
        "usuario": getattr(request.state, "usuario", None),
        "recado": request.query_params.get("recado"),
        "erro": request.query_params.get("erro"),
        "rotulo_do_evento": ROTULO_DO_EVENTO,
        "rotulo_do_ingresso": ROTULO_DO_INGRESSO,
    }
    dados.update(contexto or {})
    return templates.TemplateResponse(request, nome, dados, status_code=status_code)
