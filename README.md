# Focus vs. Realidade

[![CI](https://github.com/tiagogregorio/focus-vs-realidade/actions/workflows/ci.yml/badge.svg)](https://github.com/tiagogregorio/focus-vs-realidade/actions/workflows/ci.yml)

**Quanto o mercado erra quando prevê a inflação, os juros e o câmbio do Brasil?**

Pipeline de dados que coleta as projeções do **Boletim Focus** (Banco Central) e compara com os
**valores que de fato aconteceram**, medindo o tamanho, a direção e a evolução do erro ao longo do ano.

> Projeto educacional de engenharia de dados com dados públicos. Não é recomendação de investimento.

## Perguntas que o projeto responde

- Em média, quanto a mediana do Focus erra o IPCA e a Selic de fim de ano?
- O mercado erra mais para cima ou para baixo? Existe viés?
- Quantos meses antes do fim do ano a projeção passa a ficar "boa"?
- Em quais anos o erro foi maior, e o que aconteceu naquele período?

## Arquitetura

```
APIs do BCB (SGS + Focus/Olinda)
        │  extract  (Python: requests, retentativas, paginação OData)
        ▼
  raw       Postgres (Docker)     dados como vieram da fonte, carga idempotente
        │  transform (SQL)
        ▼
  staging   valor realizado por ano + uma projeção por mês, com as definições do Focus
        ▼
  marts     forecast_errors · error_by_horizon · year_summary · consensus_vs_top5
        │
        ▼
  Parquet  ──►  dashboard (Streamlit)     roda sem banco; dados atualizados toda segunda pelo GitHub Actions
```

### Definições usadas (as mesmas que o Focus pede aos participantes)

| Indicador | Valor realizado |
|---|---|
| IPCA | IPCA acumulado em 12 meses em dezembro (SGS 13522) |
| Selic | Meta Selic na última observação do ano (SGS 432) |
| Câmbio | Média da PTAX de venda em dezembro a partir de 2021; último dia útil do ano até 2020 (SGS 1) |
| PIB | Variação real anual (SGS 7326); a primeira divulgação é revisada depois |

- **Erro** = realizado − projetado. Positivo: o mercado **subestimou** o indicador.
- **Horizonte** = meses entre a pesquisa e dezembro do ano projetado (11 = janeiro do próprio ano).
- **Consenso**: mediana de quem atualizou nos últimos 30 dias, como no relatório semanal.
- **Top 5**: grupo do ranking de longo prazo do BCB (`tipoCalculo = L`), o que usa projeções anuais.

## Fontes de dados

| Fonte | O que traz | Acesso |
|---|---|---|
| [SGS – Banco Central](https://dadosabertos.bcb.gov.br/) | Valores realizados: IPCA (433, 13522), meta Selic (432), câmbio PTAX (1), PIB (7326) | API pública, sem chave |
| [Expectativas de Mercado – Focus](https://dadosabertos.bcb.gov.br/dataset/expectativas-mercado) | Projeções anuais do consenso (média, mediana, desvio, nº de respondentes) | API OData pública, sem chave |
| Focus Top 5 (mesma API) | Projeções anuais das 5 instituições que mais acertam, segundo o ranking do BCB | API OData pública, sem chave |

## Status

- [x] Estrutura do repositório e empacotamento (`pyproject.toml`, layout `src/`)
- [x] Extração do SGS com janelas de 10 anos (limite da API) e retentativas
- [x] Extração do Focus (consenso e Top 5) com paginação OData e validação de esquema
- [x] Carga idempotente no Postgres (Docker): `COPY` para tabela temporária + `INSERT ... ON CONFLICT`
- [x] Testes unitários e de integração com Postgres real; CI no GitHub Actions
- [x] Modelagem em SQL (staging → marts): erro por horizonte, viés, resumo anual e consenso × Top 5
- [x] Dashboard em Streamlit com filtros (indicador, fonte, período) e visões ano a ano, mês a mês e por antecedência
- [x] Atualização semanal automática dos dados (GitHub Actions, toda segunda após o Focus)
- [ ] Dashboard publicado online (Streamlit Community Cloud)
- [ ] Versão 2: modelos de machine learning para tentar bater o Focus
- [ ] Versão na AWS (S3 + Glue + Athena)

## Como rodar (Windows)

Pré-requisitos: Python 3.12 e Docker Desktop.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

copy .env.example .env               # depois troque a senha dentro do .env
docker compose up -d                 # sobe o Postgres na porta 5433

python -m focus_vs_realidade.pipeline          # extrai do BCB, grava no Postgres e monta os marts
python -m focus_vs_realidade.pipeline --transform-only   # só remonta os marts
python scripts/report.py                       # principais resultados no terminal + CSVs em data/marts
python -m focus_vs_realidade.pipeline --transform-only --export   # gera dashboard/data/*.parquet
streamlit run dashboard/app.py                 # abre o dashboard no navegador
pytest                                         # testes (os de integração pedem FVR_TEST_DATABASE_URL)
python scripts/smoke_test_api.py               # checagem ao vivo nas APIs do BCB
```

Rodar o pipeline de novo não duplica dados: as linhas existentes são atualizadas.

## Estrutura

```
src/focus_vs_realidade/
  extract/sgs.py       indicadores realizados (SGS)
  extract/focus.py     expectativas do Focus, consenso e Top 5 (OData)
  load/postgres.py     carga idempotente no Postgres
  transform.py         monta as views de staging e as tabelas de marts
  pipeline.py          execução ponta a ponta (CLI)
  export.py            exporta os marts em Parquet para o dashboard
  config.py            configurações via variáveis de ambiente / .env
  http.py              sessão HTTP com retentativas
sql/raw/               criação das tabelas da camada raw
sql/transform/         staging (views) e marts (tabelas) em SQL
dashboard/             app Streamlit e os dados em Parquet que ele lê
tests/                 testes unitários, de integração e de ponta a ponta
scripts/               checagem das APIs, relatório de resultados e exportação para CSV
.github/workflows/     CI a cada push e atualização semanal dos dados
```

## Autor

**Tiago Rodrigues Gregório** · Engenheiro de Computação (Inatel) · Gestão Financeira
