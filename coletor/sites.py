"""Leitores específicos por portal (mais confiáveis que o extrator genérico).
Cada função recebe (url, soup, texto_limpo) e devolve o mesmo dicionário do extrator genérico."""
from __future__ import annotations

import re
from datetime import date

from .modelo import brl, chave, tipo_imovel

RS = r"R\$\s*([\d.]+,\d{2})"


def _data(d: str, a: str, m: str) -> str:
    a = int(a)
    a = a + 2000 if a < 100 else a
    return f"{a:04d}-{int(m):02d}-{int(d):02d}"


def _pagamentos(trecho: str) -> list:
    t = chave(trecho)
    pg = ["À vista"]
    if re.search(r"parcel|\d+x\b|\d+ parcelas", t):
        pg.append("Parcelado")
    if "financiamento" in t and "exceto financiamento" not in t:
        pg.append("Financiamento")
    if "fgts" in t and "exceto financiamento imobiliario ou uso de fgts" not in t:
        pg.append("FGTS")
    return pg


def _ocupacao(trecho: str) -> str:
    t = chave(trecho)
    if re.search(r"\bimovel desocupado|\bencontra se desocupado|\bdesocupado\b", t):
        return "Desocupado"
    if re.search(r"\bimovel ocupado|\bencontra se ocupado|\bocupado\b", t):
        return "Ocupado"
    return "Não informado"


def _praca_vigente(pracas: list[tuple[str, float]]) -> tuple:
    """pracas = [(AAAA-MM-DD, valor), ...] em ordem. Devolve (data, valor, nº da praça)."""
    hoje = date.today().isoformat()
    for i, (d, v) in enumerate(pracas, 1):
        if d >= hoje:
            return d, v, i
    return (pracas[-1][0], pracas[-1][1], len(pracas)) if pracas else (None, None, None)


def zuk(url: str, soup, texto: str) -> dict:
    t = re.sub(r"\s+", " ", texto)
    ini = re.search(r"Z-\d+-\d+", t)
    corpo = t[ini.start():] if ini else t
    pracas = [(_data(d, a, m), brl(v)) for d, m, a, v in
              re.findall(r"\d[ºª°] Leil[ãa]o (\d{2})/(\d{2})/(\d{2,4}) às \S+ (?:\d+ )?" + RS, corpo)]
    fim, lance, n = _praca_vigente(pracas)
    if lance is None:
        m = (re.search(r"Em leil[ãa]o pelo valor de " + RS, corpo)
             or re.search(r"Lance (?:inicial|m[ií]nimo):?[^R]{0,60}" + RS, corpo)
             or re.search(r"(?:Valor de venda|Valor)\s*:?\s*" + RS, corpo))
        lance = brl(m.group(1)) if m else None
        m = re.search(r"Encerra em (\d{2})/(\d{2})/(\d{2,4})", corpo)
        fim = _data(m.group(1), m.group(3), m.group(2)) if m else None
    aval = re.search(r"[Aa]valia[çc][ãa]o\s*:?\s*" + RS, corpo)
    loc = re.search(r"em leil[ãa]o (.+?) - ([^-]+?) - ([^-/]+?) / CE", corpo)
    partes = url.split("/imovel/")[-1].split("/")
    slug = lambda s: s.replace("-", " ")
    desc = corpo[corpo.find("Descrição do imóvel"):][:700] if "Descrição do imóvel" in corpo else corpo[:700]
    proc = re.search(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}", corpo)
    judicial = bool(proc) or "leilão judicial" in corpo[:3000].lower()
    unico = bool(re.search(r"Em leil[ãa]o pelo valor de|Lance inicial", corpo))
    mod = (f"Judicial – {n}ª praça" if judicial and n else "Judicial") if judicial else (
        f"Extrajudicial – {n}º leilão" if n else "Extrajudicial – leilão único" if unico else "Venda direta / proposta")
    pg = corpo[corpo.find("Formas de pagamento"):][:600] if "Formas de pagamento" in corpo else ""
    deb = None
    if re.search(r"ser[ãa]o quitados pelo (banco|vendedor|comitente)", corpo, re.I):
        deb = True
    elif re.search(r"d[ée]bitos?.{0,80}(por conta|responsabilidade) do (arrematante|comprador|adquirente)", corpo, re.I):
        deb = False
    area = None
    for rot in ("privativa", "construída", "útil", "total", "do terreno", "terreno"):
        area = re.search(r"Metragem " + rot + r" ([\d.,]+)\s*m", corpo)
        if area:
            break
    q = re.search(r"Dormit[óo]rios? (\d+)|(\d+) dormit", corpo, re.I)
    return {
        "eh_imovel": True, "uf": "CE",
        "cidade": loc.group(3).strip() if loc else slug(partes[1]) if len(partes) > 1 else "",
        "bairro": loc.group(2).strip() if loc else slug(partes[2]) if len(partes) > 2 else "",
        "endereco": loc.group(1).strip()[:160] if loc else "",
        "tipo": tipo_imovel(desc) if tipo_imovel(desc) != "Outro" else tipo_imovel(corpo[:300]),
        "area_m2": brl(area.group(1)) if area else None,
        "quartos": int(next(g for g in q.groups() if g)) if q else None,
        "avaliacao": brl(aval.group(1)) if aval else None, "lance_minimo": lance,
        "modalidade": mod, "data_encerramento": fim,
        "ocupacao": _ocupacao(re.search(r"Imóvel (des)?ocupado", corpo).group(0)) if re.search(r"Imóvel (des)?ocupado", corpo) else "Não informado",
        "pagamentos": _pagamentos(pg) if pg else ["À vista"],
        "debitos_pelo_vendedor": deb, "processo": proc.group(0) if proc else "",
        "comitente": "",
    }


def mega(url: str, soup, texto: str) -> dict:
    t = re.sub(r"\s+", " ", texto)
    t = re.sub(r"(Lote \d+ ){3,}", " ", t)
    i = t.find("Valor inicial")
    j = t.find("Descrição Condições de pagamento")
    cab = t[i:j if j > i else i + 2500]
    desc = t[j:j + 1500] if j > 0 else ""
    m = re.search(r"Valor inicial " + RS + r" (\w+)", cab)
    lance = brl(m.group(1)) if m else None
    natureza = (m.group(2) if m else "").lower()
    aval = re.search(r"Valor de Avalia[çc][ãa]o " + RS, cab)
    loc = re.search(r"Localiza[çc][ãa]o (.+?), CE\b", cab)
    partes = [p.strip() for p in loc.group(1).split(",")] if loc else []
    cidade = partes[-1] if partes else ""
    bairro = partes[-2] if len(partes) >= 2 else ""
    endereco = ", ".join(partes[:-2]) if len(partes) > 2 else ""
    # praças: primeiro grupo de <div class="instance"> da página (o lote em exibição)
    pracas = []
    primeiro = soup.select_one("div.instance")
    grupo = primeiro.parent.find_all("div", class_="instance", recursive=False) if primeiro else []
    for inst in grupo:
        it = inst.get_text(" ", strip=True)
        md = re.search(r"Data:\s*(\d{2})/(\d{2})/(\d{4})", it)
        mv = re.search(RS, it)
        if md:
            pracas.append((_data(md.group(1), md.group(3), md.group(2)), brl(mv.group(1)) if mv else lance))
    fim, lance2, n = _praca_vigente(pracas)
    if lance2:
        lance = lance2
    if len(pracas) < 2:
        n = None
    proc = re.search(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}", cab + desc[:600])
    mod = "Judicial" if natureza.startswith("judicial") else ("Venda direta" if "direta" in natureza else "Extrajudicial")
    if n:
        mod += f" – {n}ª praça" if mod == "Judicial" else (f" – {n}º leilão" if mod == "Extrajudicial" else "")
    area = re.search(r"Área ([\d.,]+) m2", cab)
    q = re.search(r"Quartos (\d+)", cab)
    seg = url.split("/imoveis/")[-1].split("/")[0]
    com = re.search(r"Comitente (.+?) Leiloeiro", cab)
    ocup = _ocupacao(cab[:400]) if re.search(r"OCUPADO", cab[:400]) else _ocupacao(desc[:500])
    deb = None
    if re.search(r"d[ée]bitos?.{0,120}(quitad|pagos?|responsabilidade) (pelo|do) (vendedor|comitente|banco)", desc, re.I):
        deb = True
    elif re.search(r"d[ée]bitos?.{0,120}(por conta|responsabilidade) do (arrematante|comprador)", desc, re.I):
        deb = False
    return {
        "eh_imovel": True, "uf": "CE" if loc else "", "cidade": cidade, "bairro": bairro, "endereco": endereco,
        "tipo": tipo_imovel(url.split("/")[-1][:60] + " " + seg),
        "area_m2": brl(area.group(1)) if area else None, "quartos": int(q.group(1)) if q else None,
        "avaliacao": (brl(aval.group(1)) or None) if aval else None, "lance_minimo": lance,
        "modalidade": mod, "data_encerramento": fim, "ocupacao": ocup,
        "pagamentos": _pagamentos(desc[:1200]), "debitos_pelo_vendedor": deb,
        "processo": proc.group(0) if proc else "", "comitente": com.group(1).strip() if com else "",
    }


PARSERS = {"zuk": zuk, "mega": mega}
