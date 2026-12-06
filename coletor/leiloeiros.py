"""Coletor genérico para sites de leiloeiros (judiciais TJCE/TRF5/TRT7 e extrajudiciais).

Cada site é descrito em config/fontes.yaml. O robô:
  1. abre as páginas de listagem e junta os links de lotes (regex do site ou heurística);
  2. abre cada lote, pega o texto e, se houver, o PDF do edital;
  3. extrai os campos com IA (Claude, se ANTHROPIC_API_KEY existir) ou por regex (fallback).
Só ficam lotes de imóveis no Ceará.
"""
from __future__ import annotations

import io
import json
import os
import re
import time
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .modelo import Lote, brl, chave, ocupacao_do_texto, tipo_imovel
from .rede import get
from .sites import PARSERS

PADRAO_LINK = re.compile(r"(lote|imovel|imoveis|leilao/\d|item|bem)[^#]*\d", re.I)
TTL_OK, TTL_NAO = 20 * 3600, 7 * 86400  # relê lotes válidos 1x/dia; descartados 1x/semana
MODELO_IA = os.getenv("MODELO_IA", "claude-haiku-5-5")

PROMPT = """Extraia os dados do lote de leilão abaixo. Responda APENAS um JSON com as chaves:
eh_imovel (bool), uf (sigla), cidade, bairro, endereco, tipo (Apartamento|Casa|Casa em condomínio|Terreno|Sala comercial|Loja|Galpão|Prédio|Imóvel rural|Outro),
area_m2 (número ou null), quartos (int ou null), avaliacao (número em reais ou null),
lance_minimo (número: menor lance aceito na praça vigente), modalidade (ex.: "Judicial – 1ª praça", "Judicial – 2ª praça", "Extrajudicial (Lei 9.514)", "Venda direta"),
data_encerramento (AAAA-MM-DD da praça vigente ou null), ocupacao ("Ocupado"|"Desocupado"|"Não informado"),
pagamentos (lista entre "À vista","Parcelado (art. 895 CPC)","Financiamento","FGTS","Recursos próprios + parcelas"),
debitos_pelo_vendedor (true se IPTU/condomínio anteriores são quitados com o preço ou pelo vendedor; false se ficam com o arrematante; null se não diz),
processo (número CNJ ou ""), comitente (vendedor/banco/vara).
Não invente: use null quando o texto não informar.

TEXTO:
"""


def _ia(texto: str) -> dict | None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic

        cli = anthropic.Anthropic()
        r = cli.messages.create(
            model=MODELO_IA, max_tokens=800,
            messages=[{"role": "user", "content": PROMPT + texto[:24000]}],
        )
        bruto = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        return json.loads(bruto[bruto.find("{"): bruto.rfind("}") + 1])
    except Exception as e:  # noqa: BLE001
        print(f"   IA falhou: {e}")
        return None


def _regex(texto: str) -> dict:
    t = chave(texto)
    valores = [brl(v) for v in re.findall(r"R\$\s*([\d.]+,\d{2})", texto)]
    valores = [v for v in valores if v and v > 1000]
    aval = None
    m = re.search(r"avalia[cç][aã]o[^R]{0,40}R\$\s*([\d.]+,\d{2})", texto, re.I)
    if m:
        aval = brl(m.group(1))
    lance = None
    for rot in (r"2[ºªo°]?\s*(pra[cç]a|leil[aã]o)", r"lance\s*m[ií]nimo", r"1[ºªo°]?\s*(pra[cç]a|leil[aã]o)"):
        m = re.search(rot + r"[^R]{0,60}R\$\s*([\d.]+,\d{2})", texto, re.I)
        if m:
            lance = brl(m.groups()[-1])
            break
    if lance is None and valores:
        lance = min(valores)
    datas = re.findall(r"(\d{2})/(\d{2})/(\d{4})", texto)
    area = re.search(r"([\d.,]+)\s*m(²|2)", texto)
    proc = re.search(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}", texto)
    mod = "Judicial – 2ª praça" if re.search(r"2[ºªo°]?\s*pra[cç]a", t) else (
        "Judicial – 1ª praça" if "praca" in t else ("Extrajudicial (Lei 9.514)" if "9 514" in t or "fiduciari" in t else "Leilão"))
    pg = ["À vista"] + (["Parcelado (art. 895 CPC)"] if "parcel" in t else [])
    return {
        "eh_imovel": any(k in t for k in ("imovel", "apartamento", "casa", "terreno", "matricula")),
        "uf": "CE" if re.search(r"\b(ce|ceara)\b", t) else None,
        "avaliacao": aval, "lance_minimo": lance, "modalidade": mod,
        "data_encerramento": f"{datas[-1][2]}-{datas[-1][1]}-{datas[-1][0]}" if datas else None,
        "ocupacao": ocupacao_do_texto(texto), "pagamentos": pg,
        "area_m2": brl(area.group(1)) if area else None, "processo": proc.group(0) if proc else "",
        "tipo": tipo_imovel(texto[:600]),
    }


def _pdf_texto(s, url: str) -> str:
    try:
        from pypdf import PdfReader

        r = PdfReader(io.BytesIO(get(s, url, pausa=1.0).content))
        return "\n".join((p.extract_text() or "") for p in r.pages[:12])
    except Exception:
        return ""


def _links(s, site: dict) -> list[str]:
    rx = re.compile(site["regex_lote"], re.I) if site.get("regex_lote") else PADRAO_LINK
    host = urlparse(site["listagens"][0]).netloc
    achados = []
    for url in site["listagens"]:
        for pag in range(1, int(site.get("paginas", 1)) + 1):
            u = url.replace("{pagina}", str(pag))
            try:
                soup = BeautifulSoup(get(s, u).text, "html.parser")
            except Exception as e:  # noqa: BLE001
                print(f"   listagem falhou {u}: {e}")
                break
            for a in soup.find_all("a", href=True):
                h = urljoin(u, a["href"]).split("#")[0]
                if site.get("sem_query"):
                    h = h.split("?")[0]
                if urlparse(h).netloc.endswith(host.replace("www.", "")) and rx.search(h) and h not in achados:
                    achados.append(h)
            if "{pagina}" not in url:
                break
    return achados[: int(site.get("max_lotes", 60))]


def coletar_site(s, site: dict, cache: dict) -> list[dict]:
    out = []
    for link in _links(s, site):
        c = cache.get(link)
        if c and time.time() - c["t"] < (TTL_OK if c["v"] else TTL_NAO):
            if c["v"]:
                out.append(c["v"])
            continue
        try:
            soup = BeautifulSoup(get(s, link).text, "html.parser")
        except Exception:
            continue
        for t in soup(["script", "style", "noscript"]):
            t.decompose()
        texto = soup.get_text("\n", strip=True)
        edital = next((urljoin(link, a["href"].strip()) for a in soup.find_all("a", href=True)
                       if ".pdf" in a["href"].lower() and "edital" in (a["href"] + a.get_text()).lower()), "")
        if site.get("parser") in PARSERS:
            try:
                d = PARSERS[site["parser"]](link, soup, texto)
            except Exception as e:  # noqa: BLE001
                print(f"   leitor {site['parser']} falhou em {link}: {e}")
                d = {}
            if d.get("lance_minimo") and d.get("uf") == "CE" and d.get("cidade"):
                L = _lote(site, link, d, edital)
                cache[link] = {"t": time.time(), "v": L}
                out.append(L)
                if len(out) <= 3:
                    print("   exemplo:", {k: L[k] for k in ("cidade", "bairro", "tipo", "area", "avaliacao", "lance_min", "modalidade", "data_fim", "ocupacao", "pagamentos", "debitos_vendedor")})
            else:
                cache[link] = {"t": time.time(), "v": None}
                print(f"   descartado (sem lance/fora do CE): {link}")
            continue
        if edital:
            texto += "\n\nEDITAL:\n" + _pdf_texto(s, edital)
        d = _ia(texto) or _regex(texto)
        if not d.get("eh_imovel") or (d.get("uf") or "").upper() not in ("CE", "") or not d.get("lance_minimo"):
            cache[link] = {"t": time.time(), "v": None}
            continue
        L = _lote(site, link, d, edital)
        cache[link] = {"t": time.time(), "v": L}
        out.append(L)
    return out


def _lote(site: dict, link: str, d: dict, edital: str) -> dict:
    return Lote(
            fonte=site["id"], fonte_nome=site["nome"], link=link,
            modalidade=d.get("modalidade") or site.get("modalidade_padrao", "Leilão"),
            tipo=d.get("tipo") or "Outro", cidade=d.get("cidade") or "", bairro=d.get("bairro") or "",
            endereco=d.get("endereco") or "", area=d.get("area_m2"), quartos=d.get("quartos"),
            avaliacao=brl(d.get("avaliacao")), lance_min=brl(d.get("lance_minimo")),
            ocupacao=d.get("ocupacao") or "Não informado", pagamentos=d.get("pagamentos") or ["À vista"],
            debitos_vendedor=d.get("debitos_pelo_vendedor"), edital_url=edital,
            data_fim=d.get("data_encerramento"), leiloeiro=(d.get("comitente") or site["nome"]), processo=d.get("processo") or "",
            descricao=(d.get("comitente") or "")[:200],
        ).finalizar()
