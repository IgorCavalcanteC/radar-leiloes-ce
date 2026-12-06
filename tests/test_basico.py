"""Testes offline: python -m pytest -q"""
from coletor import caixa, leiloeiros, mercado
from coletor.cripto import cifrar, decifrar

CSV = (
    " Lista de Imóveis da Caixa\n\n"
    "N° do imóvel;UF;Cidade;Bairro;Endereço;Preço;Valor de avaliação;Desconto;Descrição;Modalidade de venda;Link de acesso\n"
    "1444400123456 ;CE;FORTALEZA ;GRANJA LISBOA;RUA DALLAS,N. 441;66.280,07;125.000,00;46.97;"
    "Casa, 0.00 de área total, 70.00 de área privativa, 120.00 de área do terreno, 2 qto(s), WC.;Venda Online;"
    "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1444400123456\n"
).encode("latin-1")


def test_csv_caixa():
    r = caixa.ler_csv(CSV)
    assert len(r) == 1 and r[0]["cidade"] == "FORTALEZA"
    assert caixa._desc(r[0]["desc"]) == (70.0, 2)


def test_coletar_caixa_sem_rede(monkeypatch):
    class R:
        content = CSV
    monkeypatch.setattr(caixa, "get", lambda *a, **k: R())
    monkeypatch.setattr(caixa, "detalhe", lambda s, i: {"pagamentos": ["À vista", "FGTS"], "data_fim": None,
                                                         "edital_url": "", "ocupacao": "Ocupado", "debitos_vendedor": True})
    [l] = caixa.coletar(None, "CE", {})
    assert l["cidade"] == "Fortaleza" and l["lance_min"] == 66280.07 and l["desconto"] == 47.0
    assert l["tipo"] == "Casa" and l["ocupacao"] == "Ocupado" and "FGTS" in l["pagamentos"]


def test_regex_leiloeiro():
    t = ("Apartamento no bairro Aldeota, Fortaleza/CE, 85,00 m². Avaliação: R$ 400.000,00. "
         "1ª Praça 10/12/2026: R$ 400.000,00. 2ª Praça 17/12/2026: R$ 200.000,00. Imóvel ocupado. "
         "Processo 0201234-55.2020.8.06.0001. Admite parcelamento.")
    d = leiloeiros._regex(t)
    assert d["uf"] == "CE" and d["avaliacao"] == 400000 and d["lance_minimo"] == 200000
    assert d["modalidade"] == "Judicial – 2ª praça" and d["ocupacao"] == "Ocupado"
    assert d["data_encerramento"] == "2026-12-17" and d["area_m2"] == 85.0


def test_mercado(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("cidade;bairro;tipo;rs_m2;fonte;data\nFortaleza;Granja Lisboa;;2000;teste;2026-12\n", encoding="utf-8")
    l = {"cidade": "Fortaleza", "bairro": "Granja Lisboa", "tipo": "Casa", "area": 70, "lance_min": 66280, "ocupacao": "Ocupado"}
    mercado.enriquecer(l, mercado.carregar(p))
    assert l["valor_mercado"] == 140000 and l["margem"] is not None


def test_cripto():
    env = cifrar({"a": "ção"}, "s3nha")
    assert decifrar(env, "s3nha") == {"a": "ção"}
