"""Tela de risco-país (EMBI+) × dívida pública e composição da Dívida Pública Federal."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from modulo_risco_soberano import (URL_ESTOQUE_DPF_PAGINA, URL_IFI_PAGINA, baixar_dbgg_bcb, baixar_embi,
                                   baixar_estoque_dpf, baixar_projecoes_ifi, comparar, composicao_dpf, embi_mensal,
                                   ultimo_embi)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def carregar_dados_soberano() -> dict:
    """EMBI+ (IPEADATA), dívida bruta/PIB (Banco Central) e projeções da IFI, com avisos de falha."""
    avisos = []
    try:
        embi = baixar_embi()
    except Exception as erro:
        embi = pd.DataFrame(columns=["data", "embi_pontos"])
        avisos.append(f"EMBI+ indisponível no IPEADATA agora ({erro}).")
    try:
        dbgg = baixar_dbgg_bcb()
    except Exception as erro:
        dbgg = pd.DataFrame(columns=["data", "dbgg_pct_pib"])
        avisos.append(f"Dívida bruta indisponível no Banco Central agora ({erro}).")
    try:
        ifi = baixar_projecoes_ifi()
    except Exception as erro:
        ifi = None
        avisos.append(f"Projeções da IFI indisponíveis agora ({erro}).")
    return {"embi": embi, "dbgg": dbgg, "ifi": ifi, "avisos": avisos}


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def carregar_composicao_dpf() -> dict:
    """Composição da DPF por moeda e por indexador (Tesouro Transparente), com aviso em caso de falha."""
    try:
        estoque = baixar_estoque_dpf()
        return {"moeda": composicao_dpf(estoque, "moeda"), "indexador": composicao_dpf(estoque, "indexador"),
                "aviso": None}
    except Exception as erro:
        return {"moeda": None, "indexador": None,
                "aviso": f"Composição da Dívida Pública Federal indisponível no Tesouro Transparente agora ({erro})."}


def mostrar():
    st.subheader("🌎 Risco-País (EMBI+) × Dívida Pública sobre o PIB")
    st.caption("EMBI+ Brasil: IPEADATA (JP Morgan). Dívida Bruta do Governo Geral (% do PIB): Banco Central "
               "(SGS 13762) para o histórico e IFI – Instituição Fiscal Independente do Senado para as projeções.")

    with st.spinner("Buscando EMBI+ (IPEADATA), dívida pública (Banco Central) e projeções da IFI..."):
        dados_soberano = carregar_dados_soberano()
    for aviso in dados_soberano["avisos"]:
        st.warning(aviso)
    embi_d, dbgg_m, ifi = dados_soberano["embi"], dados_soberano["dbgg"], dados_soberano["ifi"]

    col_e1, col_e2, col_e3, col_e4 = st.columns(4)
    embi_pts, embi_data = ultimo_embi(embi_d)
    col_e1.metric("🌎 EMBI+ Brasil (última leitura)", f"{embi_pts:.0f} pontos-base",
                  help="100 pontos-base = 1 p.p. de prêmio sobre os títulos do Tesouro americano")
    col_e1.caption(f"em {embi_data:%d/%m/%Y}" if embi_data is not None else "série indisponível")
    if not dbgg_m.empty:
        ult = dbgg_m.iloc[-1]
        col_e2.metric("Dívida Bruta / PIB (Banco Central)", f"{ult['dbgg_pct_pib']:.2f}%".replace(".", ","))
        col_e2.caption(f"referência {ult['data']:%m/%Y}")
    if ifi is not None and not ifi["projecoes"].empty:
        proj = ifi["projecoes"].set_index("ano")["dbgg_pct_pib"]
        for coluna, ano in [(col_e3, 2030), (col_e4, 2035)]:
            if ano in proj.index:
                coluna.metric(f"Projeção IFI para {ano}", f"{proj[ano]:.1f}%".replace(".", ","))
                coluna.caption(f"cenário base, atualizado em {ifi['atualizacao']}")
    if embi_data is not None and embi_data < pd.Timestamp.today() - pd.Timedelta(days=60):
        st.info(f"A série pública do EMBI+ no IPEADATA termina em {embi_data:%m/%Y}: o JP Morgan encerrou a "
                "distribuição gratuita. A comparação usa o período em que as duas séries existem.")

    layout_soberano = dict(height=540, font=dict(size=15), title_font=dict(size=19),
                           legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
                           margin=dict(t=90, l=60, r=60, b=50))

    # Gráfico 1: as duas séries no tempo (eixos separados) + projeções da IFI
    embi_m = embi_mensal(embi_d)
    fig_tempo = go.Figure()
    if not embi_m.empty:
        embi_janela = embi_m[embi_m["data"] >= "2006-01-01"]
        fig_tempo.add_trace(go.Scatter(x=embi_janela["data"], y=embi_janela["embi_pontos"], name="EMBI+ (pontos-base)",
                                       line=dict(color="#d62728", width=2.5)))
    if not dbgg_m.empty:
        fig_tempo.add_trace(go.Scatter(x=dbgg_m["data"], y=dbgg_m["dbgg_pct_pib"], name="Dívida Bruta / PIB (%) – Banco Central",
                                       line=dict(color="#1f77b4", width=2.5), yaxis="y2"))
    if ifi is not None and not ifi["projecoes"].empty:
        proj_df = ifi["projecoes"].copy()
        proj_df["data"] = pd.to_datetime(proj_df["ano"].astype(str) + "-12-01")
        fig_tempo.add_trace(go.Scatter(x=proj_df["data"], y=proj_df["dbgg_pct_pib"], name="Dívida Bruta / PIB (%) – projeção IFI",
                                       mode="lines+markers", line=dict(color="#1f77b4", width=2.5, dash="dash"),
                                       yaxis="y2"))
    fig_tempo.update_layout(title="EMBI+ e Dívida Bruta do Governo Geral (% do PIB) ao longo do tempo",
                            yaxis=dict(title="EMBI+ (pontos-base)", color="#d62728"),
                            yaxis2=dict(title="Dívida Bruta / PIB (%)", overlaying="y", side="right", color="#1f77b4"),
                            hovermode="x unified", **layout_soberano)
    st.plotly_chart(fig_tempo, use_container_width=True)
    st.caption("Linha vermelha: risco-país (eixo da esquerda). Linha azul: dívida bruta sobre o PIB (eixo da "
               "direita); o trecho tracejado é a projeção da IFI.")

    # Gráfico 2 e estatísticas: relação entre as séries no período em comum
    try:
        comp = comparar(embi_m, dbgg_m)
    except ValueError as erro:
        comp = None
        st.info(f"Comparação indisponível: {erro}")
    if comp:
        st.markdown(f"#### Relação entre dívida e risco-país ({comp['inicio']:%m/%Y} a {comp['fim']:%m/%Y}, "
                    f"{comp['n_meses']} meses)")
        col_s1, col_s2, col_s3, col_s4 = st.columns(4)
        col_s1.metric("Correlação (níveis)", f"{comp['correlacao_nivel']:.2f}".replace(".", ","))
        col_s2.metric("Correlação (variação em 12 meses)", f"{comp['correlacao_variacao_12m']:.2f}".replace(".", ","))
        col_s3.metric("Sensibilidade", f"{comp['inclinacao_pb_por_pp']:+.1f}".replace(".", ",") + " p.b. por p.p.",
                      help="Variação média do EMBI+ para cada 1 ponto percentual a mais de dívida sobre o PIB")
        col_s4.metric("R² da regressão", f"{100 * comp['r2']:.1f}%".replace(".", ","),
                      help="Quanto da variação do EMBI+ é explicada pela dívida/PIB")

        base = comp["base"].assign(Ano=comp["base"]["data"].dt.year)
        fig_disp = px.scatter(base, x="dbgg_pct_pib", y="embi_pontos", color="Ano", color_continuous_scale="Viridis",
                              hover_data={"data": "|%m/%Y"},
                              labels={"dbgg_pct_pib": "Dívida Bruta / PIB (%)", "embi_pontos": "EMBI+ (pontos-base)"},
                              title="Dispersão: cada ponto é um mês (cor = ano)")
        x_reta = np.linspace(base["dbgg_pct_pib"].min(), base["dbgg_pct_pib"].max(), 50)
        fig_disp.add_trace(go.Scatter(x=x_reta, y=comp["intercepto"] + comp["inclinacao_pb_por_pp"] * x_reta,
                                      mode="lines", name="Regressão linear", line=dict(color="black", width=3, dash="dash")))
        fig_disp.update_traces(marker=dict(size=9), selector=dict(mode="markers"))
        fig_disp.update_layout(**layout_soberano)
        st.plotly_chart(fig_disp, use_container_width=True)

        def _br(valor, casas=1, sinal=False):
            return (f"{valor:+.{casas}f}" if sinal else f"{valor:.{casas}f}").replace(".", ",")

        forca = "fraca" if abs(comp["correlacao_nivel"]) < 0.4 else ("moderada" if abs(comp["correlacao_nivel"]) < 0.7 else "forte")
        st.markdown(
            f"**Leitura:** no período, a relação entre dívida e risco-país foi **{forca}** "
            f"(correlação de {_br(comp['correlacao_nivel'], 2)}). Em média, cada ponto percentual a mais de dívida "
            f"sobre o PIB veio acompanhado de {_br(comp['inclinacao_pb_por_pp'], sinal=True)} pontos-base de EMBI+, "
            f"mas a dívida explica só {_br(100 * comp['r2'], 0)}% das oscilações do risco-país: o EMBI+ reage também "
            "ao apetite global por risco, aos juros americanos, às commodities e a choques políticos, que mudam "
            "mais rápido que a trajetória da dívida. Correlação não implica causalidade.")
        if ifi is not None and not ifi["projecoes"].empty and not dbgg_m.empty:
            proj = ifi["projecoes"].set_index("ano")["dbgg_pct_pib"]
            atual = dbgg_m["dbgg_pct_pib"].iloc[-1]
            alta = proj.iloc[-1] - atual
            st.markdown(
                f"**Projeção IFI:** a dívida bruta passaria de {_br(atual)}% do PIB "
                f"({dbgg_m['data'].iloc[-1]:%m/%Y}) para {_br(proj.iloc[-1])}% em {proj.index[-1]} "
                f"({_br(alta, sinal=True)} p.p.). Aplicada a sensibilidade histórica, isso equivaleria a cerca de "
                f"{_br(comp['inclinacao_pb_por_pp'] * alta, 0, sinal=True)} pontos-base de risco-país, uma "
                "estimativa ilustrativa dado o R² baixo.")

    # Composição da Dívida Pública Federal: por moeda e por indexador (Tesouro Transparente)
    st.markdown("#### Composição da Dívida Pública Federal (DPF)")
    with st.spinner("Buscando o estoque da Dívida Pública Federal (Tesouro Transparente)..."):
        dados_dpf = carregar_composicao_dpf()
    if dados_dpf["aviso"]:
        st.warning(dados_dpf["aviso"])
    else:
        cores_dpf = {"Real": "#2a78d6", "Dólar": "#eb6834", "Euro": "#1baf7a", "Outras moedas": "#8a8985",
                     "Taxa flutuante": "#2a78d6", "Prefixado": "#eb6834", "Índice de preços": "#1baf7a",
                     "Câmbio": "#eda100", "Demais": "#8a8985"}
        meses_pt = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

        def _num_br(valor, casas=1):
            return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def _grafico_composicao(comp: pd.DataFrame, titulo: str, rotulo_externo: bool = False):
            # Uma barra por ano (posição de dezembro) e o mês mais recente, como no Relatório Mensal da Dívida
            ultimo = comp["data"].max()
            datas = sorted(set(comp.loc[comp["data"].dt.month == 12, "data"]) | {ultimo})
            base = comp[comp["data"].isin(datas)].copy()
            base["periodo"] = [str(d.year) if d.month == 12 else f"{meses_pt[d.month - 1]}/{d.year}"
                               for d in base["data"]]
            fig = go.Figure()
            for categoria in base["categoria"].cat.categories:
                serie = base[base["categoria"] == categoria]
                if serie["participacao_pct"].max() <= 0:
                    continue
                fig.add_trace(go.Bar(
                    x=serie["periodo"], y=serie["participacao_pct"], name=categoria,
                    marker=dict(color=cores_dpf[categoria], line=dict(width=0)),
                    customdata=serie["valor_bi"],
                    # Rótulo só nas fatias grandes o bastante para caber o número
                    text=[f"{v:.0f}%" if v >= 6 else "" for v in serie["participacao_pct"]],
                    textposition="inside", insidetextanchor="middle",
                    hovertemplate="%{fullData.name}: %{y:.1f}% (R$ %{customdata:,.0f} bi)<extra></extra>"))
            if rotulo_externo:
                # A dívida é quase toda em reais: escreve acima de cada barra a fatia em moeda estrangeira
                externa = base[base["categoria"] != "Real"].groupby("periodo", sort=False)["participacao_pct"].sum()
                # Em eixo de categorias, rótulos como "2018" seriam lidos como posição: usa o índice da barra
                for posicao, valor in enumerate(externa.values):
                    fig.add_annotation(x=posicao, y=100, yshift=4, yanchor="bottom", showarrow=False,
                                       text=f"{_num_br(valor)}%", font=dict(size=13))
            legenda = {**layout_soberano["legend"], "traceorder": "normal"}
            fig.update_layout(title=titulo, barmode="stack", bargap=0.25, separators=",.",
                              yaxis=dict(title="Participação no estoque (%)", range=[0, 106 if rotulo_externo else 100],
                                         dtick=20, ticksuffix="%"),
                              xaxis=dict(title=None, type="category"), hovermode="x unified",
                              **{**layout_soberano, "height": 500, "legend": legenda})
            return fig, base[base["data"] == ultimo]

        col_dpf1, col_dpf2 = st.columns(2)
        with col_dpf1:
            fig_moeda, ult_moeda = _grafico_composicao(dados_dpf["moeda"], "Por moeda", rotulo_externo=True)
            st.plotly_chart(fig_moeda, use_container_width=True)
            estrangeira = ult_moeda[ult_moeda["categoria"] != "Real"]
            st.caption(f"Em {meses_pt[ult_moeda['data'].iloc[0].month - 1]}/{ult_moeda['data'].iloc[0].year}, "
                       f"{_num_br(estrangeira['participacao_pct'].sum())}% da DPF estava em moeda estrangeira "
                       f"(R$ {_num_br(estrangeira['valor_bi'].sum(), 0)} bi). O número acima de cada barra é a "
                       "fatia em moeda estrangeira; passe o mouse para ver dólar, euro e outras moedas.")
        with col_dpf2:
            fig_idx, ult_idx = _grafico_composicao(dados_dpf["indexador"], "Por indexador")
            st.plotly_chart(fig_idx, use_container_width=True)
            st.caption("Taxa flutuante: LFT (Selic). Prefixado: LTN e NTN-F. Índice de preços: NTN-B (IPCA) e "
                       "NTN-C (IGP-M). Câmbio: dívida externa e títulos internos atrelados ao dólar. Demais: TR e "
                       "outros indexadores.")

        with st.expander("📋 Tabela da composição no mês mais recente"):
            tabela_dpf = pd.concat([ult_moeda.assign(Grupo="Moeda"), ult_idx.assign(Grupo="Indexador")])
            tabela_dpf = tabela_dpf.rename(columns={"categoria": "Categoria", "valor_bi": "Estoque (R$ bi)",
                                                    "participacao_pct": "Participação (%)"})
            st.dataframe(tabela_dpf[["Grupo", "Categoria", "Estoque (R$ bi)", "Participação (%)"]]
                         .style.format({"Estoque (R$ bi)": _num_br,
                                 "Participação (%)": lambda v: _num_br(v, 2) + "%"}),
                         hide_index=True, use_container_width=True)
        st.caption(f"Fonte: [Tesouro Transparente – Estoque da Dívida Pública Federal]({URL_ESTOQUE_DPF_PAGINA}). "
                   "DPF = dívida mobiliária interna em mercado + dívida externa (sem os títulos na carteira do "
                   "Banco Central), o mesmo critério do Relatório Mensal da Dívida. Moeda e indexador são "
                   "deduzidos do nome de cada título.")

    with st.expander("📚 Teoria: por que dívida pública e risco-país se relacionam"):
        st.markdown(
            "O **risco-país** mede o prêmio que os investidores cobram para emprestar ao governo brasileiro em "
            "relação ao Tesouro americano (spread de inadimplência soberana). Quanto maior a **dívida sobre o "
            "PIB**, maior a dúvida sobre a capacidade de pagamento, o que tende a elevar esse prêmio. Ele entra "
            "no **CAPM com risco-país** (Assaf Neto, Lima e Araújo, 2008; Damodaran, cap. 7) e, por isso, "
            "encarece o custo de capital de todas as empresas do país.")

    col_t1, col_t2 = st.columns(2)
    with col_t1:
        if ifi is not None and not ifi["projecoes"].empty:
            st.markdown(f"**Projeções da IFI – Dívida Bruta do Governo Geral (% do PIB)** · {ifi['atualizacao']}")
            st.dataframe(ifi["projecoes"].rename(columns={"ano": "Ano", "dbgg_pct_pib": "Dívida / PIB (%)"})
                         .style.format({"Dívida / PIB (%)": "{:.2f}%"}), hide_index=True, use_container_width=True)
            st.caption(f"Fonte: [IFI – Senado Federal]({URL_IFI_PAGINA})")
    with col_t2:
        if not embi_d.empty:
            with st.expander("📊 Série diária completa do EMBI+ Brasil"):
                fig_embi = px.line(embi_d, x="data", y="embi_pontos", title="EMBI+ Brasil (diário)",
                                   labels={"data": "Data", "embi_pontos": "Pontos-base"})
                fig_embi.update_layout(height=420)
                st.plotly_chart(fig_embi, use_container_width=True)
