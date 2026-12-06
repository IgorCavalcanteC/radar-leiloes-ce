"""Diagnóstico: testa se os sites de leiloeiros respondem a partir do GitHub e mostra os links de lote.
Uso: python -m coletor.sondar URL [URL...]"""
import re
import sys
from collections import Counter
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .rede import get, sessao

PISTAS = re.compile(r"(lote|imove|leilao|leiloes|item|bem|evento|praca)", re.I)


def sondar(s, url):
    print(f"\n=== {url}")
    try:
        r = get(s, url, pausa=0.5, timeout=25)
    except Exception as e:  # noqa: BLE001
        print(f"   FALHOU: {e}")
        return
    soup = BeautifulSoup(r.text, "html.parser")
    t = soup.title.get_text(strip=True) if soup.title else ""
    print(f"   {r.status_code} {len(r.text)} bytes | título: {t[:90]} | final: {r.url}")
    if re.search(r"captcha|cloudflare|just a moment|radware|access denied", r.text[:5000], re.I):
        print("   ⚠ parece bloqueio anti-robô")
    host = urlparse(r.url).netloc.replace("www.", "")
    links = []
    for a in soup.find_all("a", href=True):
        h = urljoin(r.url, a["href"]).split("#")[0]
        if host in urlparse(h).netloc and PISTAS.search(urlparse(h).path):
            links.append((h, a.get_text(" ", strip=True)[:50]))
    pads = Counter(re.sub(r"\d+", "{n}", urlparse(h).path) for h, _ in links)
    print(f"   {len(links)} links com pistas; padrões mais comuns:")
    for p, n in pads.most_common(12):
        print(f"     {n:3d}  {p}")
    links.sort(key=lambda x: -len(re.findall(r'\d', x[0])))
    for h, txt in links[:15]:
        print(f"     - {h}  [{txt}]")
    txt = soup.get_text(" ", strip=True)
    print(f"   menções: CE/Ceará={len(re.findall(r'Cear[aá]|/CE\\b| - CE\\b', txt))} R$={txt.count('R$')} 'praça'={len(re.findall(r'pra[cç]a', txt, re.I))}")


def lote(s, url):
    """Mostra o que o extrator por regex tira de uma página de lote."""
    from . import leiloeiros
    print(f"\n=== LOTE {url}")
    soup = BeautifulSoup(get(s, url, pausa=0.5).text, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    txt = soup.get_text("\n", strip=True)
    print("   regex:", leiloeiros._regex(txt))
    from .sites import PARSERS
    nome = "zuk" if "portalzuk" in url else "mega" if "megaleiloes" in url else ""
    if nome:
        print(f"   {nome}:", PARSERS[nome](url, soup, txt))
    t1 = re.sub(r"\s+", " ", txt)
    t1 = re.sub(r"(Lote \d+ ){3,}", "[lista de lotes] ", t1)
    for k in ("Metragem", "Área", "Valor inicial", "1º Leil", "2º Leil", "1ª Pra", "valia", "cupad", "pagamento", "Encerra", "Comitente", "Processo"):
        for m in list(re.finditer(re.escape(k), t1))[:2]:
            print(f"   [{k}] …{t1[max(0, m.start() - 150):m.start() + 350]}…")
    pdfs = [a["href"] for a in soup.find_all("a", href=True) if ".pdf" in a["href"].lower()]
    print("   pdfs:", pdfs[:5])


def html(s, url):
    """Procura datas e valores no HTML bruto (inclui scripts)."""
    print(f"\n=== HTML {url}")
    h = get(s, url, pausa=0.5).text
    vistos = set()
    for m in re.finditer(r"\d{2}/\d{2}/\d{2,4}[^<\"]{0,40}|20\d{2}-\d{2}-\d{2}[T ][\d:]{5}", h):
        k = h[max(0, m.start() - 160):m.end() + 60].replace("\n", " ")
        if k[:80] in vistos:
            continue
        vistos.add(k[:80])
        print("   …", re.sub(r"\s+", " ", k))
        if len(vistos) > 14:
            break


if __name__ == "__main__":
    s = sessao()
    for u in sys.argv[1:]:
        if u.startswith("html:"):
            html(s, u[5:])
        else:
            (lote if u.startswith("lote:") else sondar)(s, u.removeprefix("lote:"))
