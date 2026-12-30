"""Risco-país (EMBI+) × Dívida Bruta do Governo Geral (% do PIB).

Fontes:
- EMBI+ Brasil: IPEADATA, série JPM366_EMBI366 (JP Morgan, diária, em pontos-base). A série pública
  termina em jul/2024, quando a distribuição gratuita foi encerrada; a última leitura é informada.
  Observação: a API OData do IPEADATA ignora $filter/$top/$orderby, por isso a série é baixada inteira
  e filtrada aqui.
- Dívida Bruta do Governo Geral (DBGG, % do PIB), histórico mensal: Banco Central, SGS 13762
  (metodologia de 2008), a mesma base usada pela IFI.
- Projeções da DBGG: IFI – Instituição Fiscal Independente do Senado (planilha "Projeções IFI",
  cenário base), https://www12.senado.leg.br/ifi/dados/dados.
- Composição da Dívida Pública Federal (DPF) por moeda e por indexador: Tesouro Transparente,
  conjunto "Estoque da Dívida Pública Federal" (CSV mensal, título a título, desde set/2017). A DPF
  oficial é a parte "Mercado" (DPMFi em mercado + DPFe): os títulos na carteira do Banco Central
  ficam de fora, como no Relatório Mensal da Dívida. O CSV não traz moeda nem indexador; os dois são
  deduzidos do nome do título (LTN, LFT, NTN-B, Global, Euro...).

Teoria (Assaf Neto, Lima e Araújo, 2008; Damodaran, cap. 7): o risco-país é o prêmio de inadimplência
soberana; a deterioração fiscal (mais dívida sobre o PIB) tende a elevar esse prêmio e, com ele, o
custo de capital de todas as empresas do país.
"""
from __future__ import annotations

import io
import json
import urllib.request
from typing import Optional

import numpy as np
import pandas as pd

URL_EMBI = "http://www.ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='JPM366_EMBI366')"
URL_DBGG_BCB = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.13762/dados?formato=json"
URL_IFI_PROJECOES = "https://www12.senado.leg.br/ifi/dados/arquivos/projecoes-ifi"
URL_IFI_PAGINA = "https://www12.senado.leg.br/ifi/dados/dados"
URL_ESTOQUE_DPF = ("https://www.tesourotransparente.gov.br/ckan/dataset/0998f610-bc25-4ce3-b32c-a873447500c2/"
                   "resource/b6280ed3-ef7e-4569-954a-bded97c2c8a1/download/estoquedpf.csv")
URL_ESTOQUE_DPF_PAGINA = "https://www.tesourotransparente.gov.br/ckan/dataset/estoque-da-divida-publica-federal"
ROTULO_DBGG_IFI = "Dívida Bruta do Governo Geral"
EMBI_PADRAO_PONTOS = 200.0
CABECALHO = {"User-Agent": "Mozilla/5.0 (PlataformaAutomacaoFinanceira)"}


def _baixar(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=CABECALHO)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ──────────────────────────────────────────────
# Leitura e tratamento (funções puras, testáveis sem rede)
# ──────────────────────────────────────────────

def ler_embi_ipeadata(conteudo: bytes) -> pd.DataFrame:
    """JSON do IPEADATA -> DataFrame diário (data, embi_pontos), sem valores vazios."""
    valores = json.loads(conteudo.decode("utf-8")).get("value", [])
    df = pd.DataFrame(valores)
    if df.empty:
        return pd.DataFrame(columns=["data", "embi_pontos"])
    df = df.rename(columns={"VALDATA": "data", "VALVALOR": "embi_pontos"})
    df["data"] = pd.to_datetime(df["data"].str[:10])
    df["embi_pontos"] = pd.to_numeric(df["embi_pontos"], errors="coerce")
    return df[["data", "embi_pontos"]].dropna().sort_values("data").reset_index(drop=True)


def ler_dbgg_bcb(conteudo: bytes) -> pd.DataFrame:
    """JSON do SGS/BCB -> DataFrame mensal (data, dbgg_pct_pib)."""
    df = pd.DataFrame(json.loads(conteudo.decode("utf-8")))
    if df.empty:
        return pd.DataFrame(columns=["data", "dbgg_pct_pib"])
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["dbgg_pct_pib"] = pd.to_numeric(df["valor"], errors="coerce")
    return df[["data", "dbgg_pct_pib"]].dropna().sort_values("data").reset_index(drop=True)


def ler_projecoes_ifi(conteudo: bytes) -> dict:
    """Planilha 'Projeções IFI' -> {'projecoes': DataFrame(ano, dbgg_pct_pib), 'atualizacao': str}."""
    planilha = pd.read_excel(io.BytesIO(conteudo), sheet_name="Projeções", header=None, engine="openpyxl")
    rotulos = planilha.iloc[:, 1].astype(str)
    linhas_divida = planilha.index[rotulos.str.contains(ROTULO_DBGG_IFI, case=False, regex=False)]
    if len(linhas_divida) == 0:
        raise ValueError("A planilha da IFI não tem a linha da Dívida Bruta do Governo Geral.")
    # Linha de cabeçalho: a última linha acima com anos (números entre 1990 e 2100)
    linha_anos = None
    for i in range(linhas_divida[0] - 1, -1, -1):
        anos = pd.to_numeric(planilha.iloc[i, 2:], errors="coerce")
        if anos.between(1990, 2100).sum() >= 3:
            linha_anos = i
            break
    if linha_anos is None:
        raise ValueError("Não encontrei a linha de anos na planilha da IFI.")
    anos = pd.to_numeric(planilha.iloc[linha_anos, 2:], errors="coerce")
    valores = pd.to_numeric(planilha.iloc[linhas_divida[0], 2:], errors="coerce")
    proj = pd.DataFrame({"ano": anos.values, "dbgg_pct_pib": valores.values}).dropna()
    proj["ano"] = proj["ano"].astype(int)
    atualizacao = next((str(v) for v in planilha.iloc[:3, 1] if "atualiza" in str(v).lower()), "")
    return {"projecoes": proj.reset_index(drop=True), "atualizacao": atualizacao.replace("Última atualização:", "").strip()}


def embi_mensal(embi_diario: pd.DataFrame) -> pd.DataFrame:
    """Média mensal do EMBI+, datada no primeiro dia do mês (mesma convenção do SGS)."""
    if embi_diario.empty:
        return pd.DataFrame(columns=["data", "embi_pontos"])
    serie = embi_diario.set_index("data")["embi_pontos"].resample("MS").mean().dropna()
    return serie.rename("embi_pontos").reset_index()


def comparar(embi_m: pd.DataFrame, dbgg_m: pd.DataFrame) -> dict:
    """Junta as séries mensais e mede a relação EMBI+ × DBGG/PIB.

    - correlação de Pearson em nível e em variação de 12 meses (a de variação evita a
      correlação espúria de duas séries com tendência);
    - regressão linear EMBI = a + b × DBGG: b é quanto o risco-país muda, em pontos-base,
      a cada 1 ponto percentual de dívida sobre o PIB.
    """
    base = pd.merge(embi_m, dbgg_m, on="data", how="inner").dropna()
    if len(base) < 24:
        raise ValueError("Período em comum curto demais para comparar as séries.")
    x, y = base["dbgg_pct_pib"].values, base["embi_pontos"].values
    inclinacao, intercepto = np.polyfit(x, y, 1)
    previsto = intercepto + inclinacao * x
    r2 = 1 - ((y - previsto) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    var12 = base.set_index("data")[["embi_pontos", "dbgg_pct_pib"]].diff(12).dropna()
    return {
        "base": base,
        "inicio": base["data"].min(),
        "fim": base["data"].max(),
        "n_meses": int(len(base)),
        "correlacao_nivel": float(np.corrcoef(x, y)[0, 1]),
        "correlacao_variacao_12m": float(var12.corr().iloc[0, 1]) if len(var12) > 12 else float("nan"),
        "inclinacao_pb_por_pp": float(inclinacao),
        "intercepto": float(intercepto),
        "r2": float(r2),
    }


def ultimo_embi(embi_diario: pd.DataFrame) -> tuple:
    """(pontos, data) da última leitura disponível; (padrão, None) se a série estiver vazia."""
    if embi_diario.empty:
        return EMBI_PADRAO_PONTOS, None
    linha = embi_diario.iloc[-1]
    return float(linha["embi_pontos"]), linha["data"]


# ──────────────────────────────────────────────
# Composição da Dívida Pública Federal (Tesouro Transparente)
# ──────────────────────────────────────────────

# Ordem das categorias nos gráficos (mesma nomenclatura do Relatório Mensal da Dívida)
INDEXADORES_DPF = ["Taxa flutuante", "Prefixado", "Índice de preços", "Câmbio", "Demais"]
MOEDAS_DPF = ["Real", "Dólar", "Euro", "Outras moedas"]


def classificar_indexador(titulo: str, tipo_divida: str) -> str:
    """Indexador do título, deduzido do nome.

    DPMFi: LFT (Selic) = taxa flutuante; LTN e NTN-F = prefixado; NTN-B e NTN-C (IGP-M) = índice
    de preços; NTN-A, NTN-D e NTN-E (dólar) = câmbio; TDA, CVS, ECTN, NTN-I/P etc. (TR e outros) = demais.
    DPFe: toda a dívida externa entra como câmbio, como no Relatório Mensal da Dívida.
    """
    if tipo_divida.strip().lower().endswith("externa"):
        return "Câmbio"
    t = titulo.strip().upper()
    if t.startswith("LFT"):
        return "Taxa flutuante"
    if t.startswith(("LTN", "NTN-F")):
        return "Prefixado"
    if t.startswith(("NTN-B", "NTN-C")):
        return "Índice de preços"
    if t.startswith(("NTN-A", "NTN-D", "NTN-E")):
        return "Câmbio"
    return "Demais"


def classificar_moeda(titulo: str, tipo_divida: str) -> str:
    """Moeda de emissão, deduzida do nome. A dívida interna é toda em reais.

    DPFe: 'Global BRL' (bônus em reais) = Real; 'Global' = Dólar; 'Euro', KfW, AFD, PROSUB e
    Société Générale = Euro; coroa sueca (SEK-FX...-SEK) e iene (JBIC) = Outras moedas. Empréstimos
    de organismos multilaterais (BID, BIRD, NDB, CAF, FIDA) são contratados majoritariamente em
    dólares e entram como Dólar.
    """
    if not tipo_divida.strip().lower().endswith("externa"):
        return "Real"
    t = titulo.strip().upper()
    if t.startswith("GLOBAL BRL"):
        return "Real"
    if t.startswith(("EURO", "KFW", "AFD", "PROSUB", "SOCGEN")):
        return "Euro"
    if t.endswith("-SEK") or t.startswith("JBIC"):
        return "Outras moedas"
    return "Dólar"


def ler_estoque_dpf(conteudo: bytes) -> pd.DataFrame:
    """CSV do Tesouro -> DataFrame (data, titulo, tipo, valor) só com a DPF em mercado."""
    df = pd.read_csv(io.BytesIO(conteudo), sep=";", dtype=str, encoding="utf-8")
    df.columns = [c.strip() for c in df.columns]
    df = df[df["Classe da Carteira"].str.strip() == "Mercado"]
    return pd.DataFrame({
        "data": pd.to_datetime(df["Mes do Estoque"].str.strip(), format="%m/%Y"),
        "titulo": df["Titulo/Contrato"].str.strip(),
        "tipo": df["Tipo de Divida"].str.strip(),
        "valor": pd.to_numeric(df["Valor do Estoque"].str.replace(".", "", regex=False)
                               .str.replace(",", ".", regex=False), errors="coerce"),
    }).dropna(subset=["valor"]).reset_index(drop=True)


def composicao_dpf(estoque: pd.DataFrame, por: str) -> pd.DataFrame:
    """Participação (%) e valor (R$ bi) de cada moeda ou indexador, mês a mês.

    Retorna colunas: data, categoria, valor_bi, participacao_pct (soma 100% em cada mês).
    """
    if por not in ("moeda", "indexador"):
        raise ValueError("por deve ser 'moeda' ou 'indexador'")
    classificar, ordem = ((classificar_moeda, MOEDAS_DPF) if por == "moeda"
                          else (classificar_indexador, INDEXADORES_DPF))
    pares = estoque[["titulo", "tipo"]].drop_duplicates()
    mapa = {(t, tp): classificar(t, tp) for t, tp in pares.itertuples(index=False)}
    base = estoque.assign(categoria=[mapa[(t, tp)] for t, tp in zip(estoque["titulo"], estoque["tipo"])])
    tabela = base.groupby(["data", "categoria"])["valor"].sum().unstack(fill_value=0.0)
    tabela = tabela.reindex(columns=ordem, fill_value=0.0)
    participacao = tabela.div(tabela.sum(axis=1), axis=0) * 100
    saida = pd.concat({"valor_bi": tabela / 1e9, "participacao_pct": participacao}, axis=1).stack(level=1, future_stack=True)
    saida.index.names = ["data", "categoria"]
    saida = saida.reset_index()
    saida["categoria"] = pd.Categorical(saida["categoria"], categories=ordem, ordered=True)
    return saida.sort_values(["data", "categoria"]).reset_index(drop=True)


# ──────────────────────────────────────────────
# Acesso à internet
# ──────────────────────────────────────────────

def baixar_embi() -> pd.DataFrame:
    return ler_embi_ipeadata(_baixar(URL_EMBI, timeout=90))


def baixar_dbgg_bcb() -> pd.DataFrame:
    return ler_dbgg_bcb(_baixar(URL_DBGG_BCB))


def baixar_projecoes_ifi() -> dict:
    return ler_projecoes_ifi(_baixar(URL_IFI_PROJECOES))


def baixar_estoque_dpf() -> pd.DataFrame:
    return ler_estoque_dpf(_baixar(URL_ESTOQUE_DPF, timeout=120))


def risco_pais_atual_pct() -> tuple:
    """(risco-país em % a.a., descrição da fonte). Usa 2,00% se a série não puder ser obtida."""
    try:
        pontos, data = ultimo_embi(baixar_embi())
        if data is not None:
            return round(pontos / 100, 2), f"EMBI+ Brasil (IPEADATA, última leitura em {data:%d/%m/%Y})"
    except Exception:
        pass
    return EMBI_PADRAO_PONTOS / 100, "valor padrão (EMBI+ indisponível)"
