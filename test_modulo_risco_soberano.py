"""Testes do modulo_risco_soberano com respostas simuladas das fontes (sem internet)."""
import io
import json

import numpy as np
import openpyxl
import pandas as pd
import pytest

import modulo_risco_soberano as rs


def _json_ipeadata(pares):
    return json.dumps({"value": [{"SERCODIGO": "JPM366_EMBI366", "VALDATA": f"{d}T00:00:00-03:00", "VALVALOR": v}
                                 for d, v in pares]}).encode()


def _planilha_ifi(com_divida=True) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Projeções"
    ws["B1"] = "Última atualização: Dez/2025"
    ws["D2"] = "Projeções (cenário base)"
    for j, ano in enumerate([2024, 2025, 2026]):
        ws.cell(row=3, column=3 + j, value=ano)
    ws["B4"] = "PIB – crescimento real (% a.a.)"
    for j, v in enumerate([3.4, 2.3, 1.7]):
        ws.cell(row=4, column=3 + j, value=v)
    if com_divida:
        ws["B5"] = "Dívida Bruta do Governo Geral (% do PIB)"
        for j, v in enumerate([76.27, 79.04, 82.70]):
            ws.cell(row=5, column=3 + j, value=v)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_ler_embi_descarta_vazios_e_ordena():
    df = rs.ler_embi_ipeadata(_json_ipeadata([("2024-07-30", 228.0), ("2024-07-28", None), ("2024-07-29", 230.0)]))
    assert list(df["embi_pontos"]) == [230.0, 228.0]
    assert rs.ultimo_embi(df) == (228.0, pd.Timestamp("2024-07-30"))


def test_ultimo_embi_serie_vazia_usa_padrao():
    pontos, data = rs.ultimo_embi(pd.DataFrame(columns=["data", "embi_pontos"]))
    assert pontos == rs.EMBI_PADRAO_PONTOS and data is None


def test_embi_mensal_faz_media_do_mes():
    diario = rs.ler_embi_ipeadata(_json_ipeadata([("2024-06-03", 200.0), ("2024-06-04", 220.0), ("2024-07-01", 250.0)]))
    mensal = rs.embi_mensal(diario)
    assert list(mensal["data"]) == [pd.Timestamp("2024-06-01"), pd.Timestamp("2024-07-01")]
    assert list(mensal["embi_pontos"]) == [210.0, 250.0]


def test_ler_dbgg_bcb():
    conteudo = json.dumps([{"data": "01/07/2026", "valor": "82.56"}, {"data": "01/08/2026", "valor": "82.86"}]).encode()
    df = rs.ler_dbgg_bcb(conteudo)
    assert df["dbgg_pct_pib"].tolist() == [82.56, 82.86]
    assert df["data"].iloc[-1] == pd.Timestamp("2026-08-01")


def test_ler_projecoes_ifi():
    r = rs.ler_projecoes_ifi(_planilha_ifi())
    assert r["atualizacao"] == "Dez/2025"
    assert r["projecoes"]["ano"].tolist() == [2024, 2025, 2026]
    assert r["projecoes"]["dbgg_pct_pib"].tolist() == pytest.approx([76.27, 79.04, 82.70])


def test_ler_projecoes_ifi_sem_linha_da_divida():
    with pytest.raises(ValueError):
        rs.ler_projecoes_ifi(_planilha_ifi(com_divida=False))


def test_comparar_recupera_relacao_linear_conhecida():
    datas = pd.date_range("2010-01-01", periods=120, freq="MS")
    divida = np.linspace(55, 85, 120)
    rng = np.random.default_rng(0)
    embi = 50 + 3 * divida + rng.normal(0, 5, 120)          # 3 p.b. por p.p. de dívida
    c = rs.comparar(pd.DataFrame({"data": datas, "embi_pontos": embi}),
                    pd.DataFrame({"data": datas, "dbgg_pct_pib": divida}))
    assert c["inclinacao_pb_por_pp"] == pytest.approx(3.0, abs=0.2)
    assert c["correlacao_nivel"] > 0.9 and c["r2"] > 0.8
    assert c["n_meses"] == 120


def test_comparar_usa_so_o_periodo_em_comum():
    datas = pd.date_range("2020-01-01", periods=60, freq="MS")
    embi = pd.DataFrame({"data": datas[:40], "embi_pontos": np.arange(40.0)})
    divida = pd.DataFrame({"data": datas[10:], "dbgg_pct_pib": np.arange(50.0) + 60})
    c = rs.comparar(embi, divida)
    assert c["inicio"] == datas[10] and c["fim"] == datas[39] and c["n_meses"] == 30


def test_comparar_periodo_curto():
    datas = pd.date_range("2020-01-01", periods=10, freq="MS")
    with pytest.raises(ValueError):
        rs.comparar(pd.DataFrame({"data": datas, "embi_pontos": range(10)}),
                    pd.DataFrame({"data": datas, "dbgg_pct_pib": range(10)}))


def test_risco_pais_atual_com_falha_de_rede(monkeypatch):
    def falha():
        raise OSError("sem rede")
    monkeypatch.setattr(rs, "baixar_embi", falha)
    pct, fonte = rs.risco_pais_atual_pct()
    assert pct == 2.0 and "padrão" in fonte


def test_risco_pais_atual_usa_ultima_leitura(monkeypatch):
    monkeypatch.setattr(rs, "baixar_embi", lambda: rs.ler_embi_ipeadata(_json_ipeadata([("2024-07-30", 228.0)])))
    pct, fonte = rs.risco_pais_atual_pct()
    assert pct == 2.28 and "30/07/2024" in fonte


# ── Composição da Dívida Pública Federal ──

CSV_ESTOQUE_DPF = (
    "Titulo/Contrato;Vencimento do Titulo/Contrato;Valor do Estoque;Quantidade do Estoque;Mes do Estoque;"
    "Classe da Carteira;Tipo de Divida\n"
    "LFT010330;01/03/2030;500,00;1,00;08/2026;Mercado;Dívida Interna\n"
    "LTN010128;01/01/2028;200,00;1,00;08/2026;Mercado;Dívida Interna\n"
    "NTN-B150835;15/08/2035;150,00;1,00;08/2026;Mercado;Dívida Interna\n"
    "NTN-F010131;01/01/2031;50,00;1,00;08/2026;Mercado;Dívida Interna\n"
    "Global 2035;01/01/2035;60,00;1,00;08/2026;Mercado;Dívida Externa\n"
    "Euro 2030;01/01/2030;25,00;1,00;08/2026;Mercado;Dívida Externa\n"
    "Global BRL 2028;01/01/2028;10,00;1,00;08/2026;Mercado;Dívida Externa\n"
    "SEK-FX2-SEK;01/01/2030;5,00;1,00;08/2026;Mercado;Dívida Externa\n"
    "LFT010330;01/03/2030;999,00;1,00;08/2026;Banco Central;Dívida Interna\n"
)


@pytest.mark.parametrize("titulo, tipo, esperado", [
    ("LFT010330", "Dívida Interna", "Taxa flutuante"),
    ("LFT-TD", "Dívida Interna", "Taxa flutuante"),
    ("LTN010128", "Dívida Interna", "Prefixado"),
    ("NTN-F010131", "Dívida Interna", "Prefixado"),
    ("NTN-B150835", "Dívida Interna", "Índice de preços"),
    ("NTN-C010131", "Dívida Interna", "Índice de preços"),
    ("NTN-A3", "Dívida Interna", "Câmbio"),
    ("CVSA", "Dívida Interna", "Demais"),
    ("Global 2035", "Dívida Externa", "Câmbio"),
])
def test_classificar_indexador(titulo, tipo, esperado):
    assert rs.classificar_indexador(titulo, tipo) == esperado


@pytest.mark.parametrize("titulo, tipo, esperado", [
    ("LFT010330", "Dívida Interna", "Real"),
    ("Global BRL 2028", "Dívida Externa", "Real"),
    ("Global 2035", "Dívida Externa", "Dólar"),
    ("BID5092/OCBR", "Dívida Externa", "Dólar"),
    ("SEK-FX2-USD", "Dívida Externa", "Dólar"),
    ("Euro 2030", "Dívida Externa", "Euro"),
    ("KfW30089", "Dívida Externa", "Euro"),
    ("SEK-FX2-SEK", "Dívida Externa", "Outras moedas"),
    ("JBICBZ-P14", "Dívida Externa", "Outras moedas"),
])
def test_classificar_moeda(titulo, tipo, esperado):
    assert rs.classificar_moeda(titulo, tipo) == esperado


def test_ler_estoque_dpf_exclui_carteira_do_banco_central():
    estoque = rs.ler_estoque_dpf(CSV_ESTOQUE_DPF.encode("utf-8"))
    assert len(estoque) == 8
    assert estoque["valor"].sum() == pytest.approx(1000.0)
    assert estoque["data"].iloc[0] == pd.Timestamp("2026-08-01")


def test_composicao_por_indexador():
    estoque = rs.ler_estoque_dpf(CSV_ESTOQUE_DPF.encode("utf-8"))
    comp = rs.composicao_dpf(estoque, "indexador").set_index("categoria")
    assert list(comp.index) == rs.INDEXADORES_DPF
    assert comp.loc["Taxa flutuante", "participacao_pct"] == pytest.approx(50.0)
    assert comp.loc["Prefixado", "participacao_pct"] == pytest.approx(25.0)
    assert comp.loc["Índice de preços", "participacao_pct"] == pytest.approx(15.0)
    assert comp.loc["Câmbio", "participacao_pct"] == pytest.approx(10.0)
    assert comp.loc["Demais", "participacao_pct"] == pytest.approx(0.0)
    assert comp["participacao_pct"].sum() == pytest.approx(100.0)


def test_composicao_por_moeda():
    estoque = rs.ler_estoque_dpf(CSV_ESTOQUE_DPF.encode("utf-8"))
    comp = rs.composicao_dpf(estoque, "moeda").set_index("categoria")
    assert comp.loc["Real", "participacao_pct"] == pytest.approx(91.0)
    assert comp.loc["Dólar", "participacao_pct"] == pytest.approx(6.0)
    assert comp.loc["Euro", "participacao_pct"] == pytest.approx(2.5)
    assert comp.loc["Outras moedas", "participacao_pct"] == pytest.approx(0.5)
    assert comp.loc["Real", "valor_bi"] == pytest.approx(910.0 / 1e9)


def test_composicao_rejeita_agrupamento_invalido():
    estoque = rs.ler_estoque_dpf(CSV_ESTOQUE_DPF.encode("utf-8"))
    with pytest.raises(ValueError):
        rs.composicao_dpf(estoque, "prazo")
