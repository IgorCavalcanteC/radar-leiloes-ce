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


if __name__ == "__main__":
    s = sessao()
    for u in sys.argv[1:]:
        sondar(s, u)
