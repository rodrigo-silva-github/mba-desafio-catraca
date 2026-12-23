"""Catraca — MVP de venda de ingressos para eventos pequenos.

O código está organizado por FEATURE, não por camada:

    app/catraca/dominio/    tipos, estados, erros e ids  (congelado no alicerce)
    app/catraca/db.py       pool, transação e migrações  (congelado no alicerce)
    app/catraca/web.py      templates e filtros          (congelado no alicerce)
    app/catraca/features/   uma pasta por feature (F1..F8)

Cada feature é dona dos seus arquivos e expõe um `roteador`. O ponto de composição é
`main.py`. Ver AGENTS.md para o mapa completo e docs/prd.md para as regras.
"""

__version__ = "1.0.0"
