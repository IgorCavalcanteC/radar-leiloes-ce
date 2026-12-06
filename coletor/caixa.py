"""Coletor da Caixa: lista oficial por UF (CSV) + página de detalhe de cada imóvel."""
from __future__ import annotations

import csv
import io
import re
import time

from bs4 import BeautifulSoup

from .modelo import Lote, brl, chave, ocupacao_do_texto, sem_acento, tipo_imovel
from .rede import get

URL_CSV = "https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_{uf}.csv"
URL_DET = "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel={id}"

COLS = {
    "id": ("n do imovel", "numero do imovel"),
    "cidade": ("cidade",),
    "bairro": ("bairro",),
    "endereco": ("endereco",),
    "preco": ("preco",),
    "aval": ("valor de avaliacao",),
    "desc": ("descricao",),
    "mod": ("modalidade de venda", "modalidade"),
    "link": ("link de acesso", "link"),
}


def _mapa(cab: list[str]) -> dict:
    m = {}
    for i, c in enumerate(cab):
        k = chave(c)
        for campo, nomes in COLS.items():
            if campo not in m and any(k.startswith(n) for n in nomes):
                m[campo] = i
    return m


def ler_csv(conteudo: bytes) -> list[dict]:
    texto = conteudo.decode("latin-1")
    linhas = texto.splitlines()
    ini = next((i for i, l in enumerate(linhas) if "link de acesso" in chave(l)), None)
    if ini is None:
        raise ValueError("Cabeçalho da lista Caixa não encontrado (layout mudou ou bloqueio).")
    rd = csv.reader(io.StringIO("\n".join(linhas[ini:])), delimiter=";")
    cab = next(rd)
    m = _mapa(cab)
    out = []
    for row in rd:
        if len(row) < len(m):
            continue
        g = lambda k: row[m[k]].strip() if k in m and m[k] < len(row) else ""
        out.append({k: g(k) for k in COLS})
    return out


def _desc(d: str) -> tuple:
    """'Apartamento, 0.00 de área total, 45.60 de área privativa, ..., 2 qto(s)' """
    area = None
    for rot in ("area privativa", "area total", "area do terreno"):
        mm = re.search(r"([\d.,]+)\s*de\s*" + rot, sem_acento(d).lower())
        if mm:
            v = brl(mm.group(1).replace(".", ","))  # Caixa usa ponto decimal na descrição
            if v and v > 0:
                area = v
                break
    q = re.search(r"(\d+)\s*qto", d)
    return area, int(q.group(1)) if q else None


def detalhe(s, id_: str) -> dict:
    html = get(s, URL_DET.format(id=id_), pausa=1.5).text
    soup = BeautifulSoup(html, "html.parser")
    txt = soup.get_text(" ", strip=True)
    t = chave(txt)
    pg = ["À vista"]
    if "financiamento" in t and "nao aceita financiamento" not in t:
        pg.append("Financiamento")
    if "fgts" in t and "nao aceita fgts" not in t and "nao permite fgts" not in t:
        pg.append("FGTS")
    if "parcelamento" in t:
        pg.append("Parcelado")
    datas = re.findall(r"(\d{2})/(\d{2})/(\d{4})", txt)
    fim = None
    if datas:
        d, m_, a = datas[-1]
        fim = f"{a}-{m_}-{d}"
    edital = ""
    for a in soup.find_all("a", href=True):
        h = a["href"]
        if h.lower().endswith(".pdf") and ("edital" in h.lower() or "edital" in chave(a.get_text())):
            edital = h if h.startswith("http") else "https://venda-imoveis.caixa.gov.br" + h
            break
    deb = None
    if "caixa paga integralmente" in t or "responsabilidade da caixa" in t:
        deb = True
    elif "responsabilidade do comprador" in t or "responsabilidade do arrematante" in t:
        deb = False
    return {"pagamentos": pg, "data_fim": fim, "edital_url": edital, "ocupacao": ocupacao_do_texto(txt), "debitos_vendedor": deb}


def coletar(s, uf: str = "CE", cache: dict | None = None, max_detalhes: int = 150) -> list[dict]:
    cache = cache if cache is not None else {}
    try:  # visita a página de download antes, para receber os cookies do site
        get(s, "https://venda-imoveis.caixa.gov.br/sistema/download-lista.asp")
    except Exception as e:  # noqa: BLE001
        print(f"   aviso: página inicial da Caixa falhou: {e}")
    resp = get(s, URL_CSV.format(uf=uf), headers={"Referer": "https://venda-imoveis.caixa.gov.br/sistema/download-lista.asp"})
    bruto = resp.content
    if b"link de acesso" not in bruto.lower() and "link de acesso" not in chave(bruto.decode("latin-1", "ignore")):
        print(f"   Caixa respondeu {resp.status_code} {resp.headers.get('content-type')} {len(bruto)} bytes:")
        print("   " + bruto[:600].decode("latin-1", "ignore").replace("\n", " "))
    lotes, novos = [], 0
    for r in ler_csv(bruto):
        area, q = _desc(r["desc"])
        id_ = re.sub(r"\D", "", r["id"])
        L = Lote(
            fonte="caixa", fonte_nome="Caixa", link=r["link"] or URL_DET.format(id=id_),
            modalidade=r["mod"] or "Venda Caixa", tipo=tipo_imovel(r["desc"]),
            cidade=r["cidade"], bairro=r["bairro"], endereco=r["endereco"], uf=uf,
            area=area, quartos=q, avaliacao=brl(r["aval"]), lance_min=brl(r["preco"]),
            leiloeiro="Caixa Econômica Federal", descricao=r["desc"], id="caixa-" + id_,
        )
        c = cache.get(id_)
        det = c["v"] if c and time.time() - c["t"] < 3 * 86400 else None
        if det is None and novos < max_detalhes:
            try:
                det = detalhe(s, id_)
                cache[id_] = {"t": time.time(), "v": det}
                novos += 1
            except Exception:
                det = None
        if det:
            for k, v in det.items():
                if v not in (None, "", []):
                    setattr(L, k, v)
        lotes.append(L.finalizar())
    return lotes
