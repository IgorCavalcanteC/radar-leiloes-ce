"""Valor de mercado por R$/m² (config/mercado.csv) para calcular a margem de cada lote.

Busca do mais específico para o mais genérico: cidade+bairro+tipo > cidade+bairro > cidade+tipo > cidade.
"""
import csv
from pathlib import Path

from .modelo import brl, chave

COMISSAO, ITBI_REG, REFORMA, DESOCUPACAO = 0.05, 0.03, 0.08, 15000.0


def carregar(caminho: Path) -> dict:
    ref = {}
    if not caminho.exists():
        return ref
    with caminho.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            v = brl(r.get("rs_m2"))
            if v:
                k = (chave(r.get("cidade", "")), chave(r.get("bairro", "")), chave(r.get("tipo", "")))
                ref[k] = {"m2": v, "fonte": r.get("fonte", ""), "data": r.get("data", "")}
    return ref


def enriquecer(lote: dict, ref: dict) -> dict:
    c, b, t = chave(lote["cidade"]), chave(lote["bairro"]), chave(lote["tipo"])
    hit = next((ref[k] for k in ((c, b, t), (c, b, ""), (c, "", t), (c, "", "")) if k in ref), None)
    lote.update(m2_mercado=None, valor_mercado=None, custo_total=None, margem=None, mercado_ref="")
    if not hit or not lote.get("area") or not lote.get("lance_min"):
        return lote
    vm = round(hit["m2"] * lote["area"], -2)
    custo = lote["lance_min"] * (1 + COMISSAO + ITBI_REG) + vm * REFORMA + (0 if lote["ocupacao"] == "Desocupado" else DESOCUPACAO)
    lote.update(
        m2_mercado=hit["m2"], valor_mercado=vm, custo_total=round(custo, -2),
        margem=round((vm - custo) / vm * 100, 1), mercado_ref=f'{hit["fonte"]} {hit["data"]}'.strip(),
    )
    return lote
