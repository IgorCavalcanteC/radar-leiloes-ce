"""Executa todas as fontes, mescla com a rodada anterior e publica docs/dados.enc + docs/estado.json."""
from __future__ import annotations

import json
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from . import caixa, leiloeiros, mercado
from .cripto import cifrar, decifrar
from .rede import sessao

RAIZ = Path(__file__).resolve().parent.parent
DOCS, CACHE = RAIZ / "docs", RAIZ / ".cache" / "cache.json"
FUSO = timezone(timedelta(hours=-3))
VERSAO_CACHE = 2  # aumente quando mudar um leitor, para reler os lotes já vistos


def _ler_json(p: Path, padrao):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return padrao


def main() -> int:
    senha = os.getenv("SENHA_SITE")
    if not senha:
        print("Defina o secret SENHA_SITE (senha de acesso ao site).")
        return 1
    cfg = yaml.safe_load((RAIZ / "config" / "fontes.yaml").read_text(encoding="utf-8"))
    cache = _ler_json(CACHE, {})
    if cache.get("versao") != VERSAO_CACHE:  # leitores mudaram: relê tudo
        cache = {"versao": VERSAO_CACHE}
    anterior = []
    if (DOCS / "dados.enc").exists():
        try:
            anterior = decifrar(_ler_json(DOCS / "dados.enc", {}), senha)["lotes"]
        except Exception:
            print("Aviso: não consegui abrir os dados anteriores (senha trocada?). Seguindo do zero.")
    agora = datetime.now(FUSO)
    s, lotes, estado = sessao(), [], []

    def rodar(fid, nome, fn):
        t0 = datetime.now(FUSO)
        try:
            res = fn()
            lotes.extend(res)
            estado.append({"id": fid, "nome": nome, "ok": True, "qtd": len(res), "quando": t0.isoformat(timespec="minutes")})
            print(f"OK  {nome}: {len(res)} lotes")
        except Exception as e:  # noqa: BLE001
            velhos = [l for l in anterior if l["fonte"] == fid]
            lotes.extend(velhos)
            estado.append({"id": fid, "nome": nome, "ok": False, "qtd": len(velhos), "erro": str(e)[:200],
                           "quando": t0.isoformat(timespec="minutes")})
            print(f"ERRO {nome}: {e} (mantidos {len(velhos)} lotes da rodada anterior)")
            traceback.print_exc(limit=1)

    cx = cfg.get("caixa", {})
    if cx.get("ativo", True):
        cc = cache.setdefault("caixa", {})
        for uf in cx.get("ufs", ["CE"]):
            rodar("caixa", f"Caixa ({uf})", lambda uf=uf: caixa.coletar(s, uf, cc, cx.get("max_detalhes_por_rodada", 150)))

    cl = cache.setdefault("leiloeiros", {})
    for site in cfg.get("leiloeiros") or []:
        if site.get("ativo", True) and site.get("listagens"):
            rodar(site["id"], site["nome"], lambda site=site: leiloeiros.coletar_site(s, site, cl))

    hoje = agora.date().isoformat()
    ref = mercado.carregar(RAIZ / "config" / "mercado.csv")
    vistos, finais = set(), []
    for l in lotes:
        if l["id"] in vistos or (l.get("data_fim") and l["data_fim"] < hoje):
            continue
        vistos.add(l["id"])
        finais.append(mercado.enriquecer(l, ref))

    DOCS.mkdir(exist_ok=True)
    (DOCS / "dados.enc").write_text(json.dumps(cifrar({"gerado": agora.isoformat(timespec="minutes"), "lotes": finais}, senha)), encoding="utf-8")
    (DOCS / "estado.json").write_text(json.dumps({"gerado": agora.isoformat(timespec="minutes"), "fontes": estado}, ensure_ascii=False, indent=1), encoding="utf-8")
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    print(f"Publicados {len(finais)} lotes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
