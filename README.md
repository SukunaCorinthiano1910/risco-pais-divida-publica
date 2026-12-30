# Risco-País e Dívida Pública

App em [Streamlit](https://streamlit.io) que compara o risco-país do Brasil (EMBI+) com a dívida pública em relação ao PIB e mostra a composição da dívida federal.

## O que ele faz

- **EMBI+ × dívida bruta/PIB** no tempo, com as projeções da IFI.
- **Relação entre as séries:** correlação em nível e em variação de 12 meses, regressão linear e dispersão.
- **Composição da Dívida Pública Federal** por moeda e por indexador, ano a ano.

## Como rodar

Precisa de Python 3.9 ou mais novo.

```bash
git clone https://github.com/SukunaCorinthiano1910/risco-pais-divida-publica.git
cd risco-pais-divida-publica
python -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Todos os dados são públicos e baixados na hora, então a primeira abertura pode demorar.

| Dado | Fonte |
|---|---|
| EMBI+ Brasil | IPEADATA (JP Morgan) |
| Dívida bruta do governo geral | Banco Central, SGS 13762 |
| Projeções da dívida | IFI, Senado Federal |
| Estoque da dívida federal | Tesouro Transparente |

## Limitações

- A série pública do EMBI+ termina em jul/2024: a comparação usa só o período em comum.
- Correlação não é causalidade.
- Moeda e indexador são deduzidos do nome de cada título.

## Estrutura

| Arquivo | Conteúdo |
|---|---|
| `app.py` | Ponto de entrada do Streamlit |
| `aba_risco_pais.py` | Tela |
| `modulo_risco_soberano.py` | Leitura das fontes, comparação e composição da dívida |
| `test_modulo_risco_soberano.py` | Testes com respostas simuladas (sem internet) |
| `pagina.py` | Evita a tradução automática do navegador, que deixa textos desatualizados na tela |

## Contribuindo

Ideias, correções e melhorias são bem-vindas. Bons pontos de partida:

- CDS de 5 anos como medida atual do risco-país;
- comparação com outros países.

Para contribuir:

1. Faça um *fork* e crie um branch para a sua mudança.
2. Rode os testes: `python -m pytest -q`.
3. Abra um *pull request* explicando o que mudou e por quê.

## Licença

[MIT](LICENSE): use, modifique e distribua à vontade, mantendo o aviso de autoria.
