"""Sessão HTTP educada: user-agent de navegador, retentativas e pausa entre chamadas."""
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
_ultimo = 0.0


def sessao() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
    r = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
    s.mount("https://", HTTPAdapter(max_retries=r))
    s.mount("http://", HTTPAdapter(max_retries=r))
    return s


def get(s: requests.Session, url: str, pausa: float = 1.0, **kw) -> requests.Response:
    global _ultimo
    espera = pausa - (time.time() - _ultimo)
    if espera > 0:
        time.sleep(espera)
    _ultimo = time.time()
    resp = s.get(url, timeout=kw.pop("timeout", 40), **kw)
    resp.raise_for_status()
    return resp
