"""Modelo de lote e utilitários de normalização."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field, asdict
from typing import Optional

TIPOS = {
    "apart": "Apartamento",
    "casa em cond": "Casa em condomínio",
    "sobrado": "Casa",
    "casa": "Casa",
    "terreno": "Terreno",
    "lote": "Terreno",
    "gleba": "Terreno",
    "sala": "Sala comercial",
    "loja": "Loja",
    "comercial": "Sala comercial",
    "galp": "Galpão",
    "armaz": "Galpão",
    "predio": "Prédio",
    "rural": "Imóvel rural",
    "fazenda": "Imóvel rural",
    "sitio": "Imóvel rural",
    "chacara": "Imóvel rural",
}


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


def chave(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", sem_acento(s).lower()).strip()


def tipo_imovel(texto: str) -> str:
    t = chave(texto)
    for k, v in TIPOS.items():
        if k in t:
            return v
    return "Outro"


def brl(v) -> Optional[float]:
    """'R$ 1.234,56' -> 1234.56 ; aceita número."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.-]", "", str(v))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1 or re.search(r"\.\d{3}$", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def titulo(s: str) -> str:
    s = (s or "").strip()
    return " ".join(p if p.lower() in {"de", "da", "do", "das", "dos", "e"} else p.capitalize() for p in s.lower().split())


@dataclass
class Lote:
    fonte: str
    fonte_nome: str
    link: str
    modalidade: str = ""
    tipo: str = "Outro"
    cidade: str = ""
    bairro: str = ""
    endereco: str = ""
    uf: str = "CE"
    area: Optional[float] = None
    quartos: Optional[int] = None
    avaliacao: Optional[float] = None
    lance_min: Optional[float] = None
    ocupacao: str = "Não informado"  # Ocupado | Desocupado | Não informado
    pagamentos: list = field(default_factory=lambda: ["À vista"])
    debitos_vendedor: Optional[bool] = None
    matricula_url: str = ""
    edital_url: str = ""
    data_fim: Optional[str] = None  # AAAA-MM-DD
    leiloeiro: str = ""
    processo: str = ""
    descricao: str = ""
    id: str = ""

    def finalizar(self) -> dict:
        if not self.id:
            self.id = self.fonte + "-" + hashlib.sha1(self.link.encode()).hexdigest()[:10]
        self.cidade = titulo(self.cidade)
        self.bairro = titulo(self.bairro)
        d = asdict(self)
        d["desconto"] = (
            round((1 - self.lance_min / self.avaliacao) * 100, 1)
            if self.avaliacao and self.lance_min and self.avaliacao > 0
            else None
        )
        return d


def ocupacao_do_texto(txt: str) -> str:
    t = chave(txt)
    if re.search(r"\bdesocupad", t):
        return "Desocupado"
    if re.search(r"\b(imovel )?ocupad", t):
        return "Ocupado"
    return "Não informado"
