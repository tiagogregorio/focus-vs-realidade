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

## Arquitetura (planejada)

```
APIs do BCB (SGS + Focus/Olinda)
        │  extract (Python, requests, retries, paginação)
        ▼
   camada raw  ──►  Postgres (Docker)
        │  transform (SQL: staging → marts)
        ▼
 métricas de erro por indicador, ano e horizonte
        │
        ▼
 dashboard (Streamlit)
```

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
- [ ] Modelagem em SQL e métricas de erro (consenso × Top 5)
- [ ] Dashboard em Streamlit, publicado online
- [ ] Versão na AWS (S3 + Glue + Athena)

## Como rodar (Windows)

Pré-requisitos: Python 3.12 e Docker Desktop.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

copy .env.example .env               # depois troque a senha dentro do .env
docker compose up -d                 # sobe o Postgres na porta 5433

python -m focus_vs_realidade.pipeline          # extrai do BCB e grava no Postgres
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
  pipeline.py          execução ponta a ponta (CLI)
  config.py            configurações via variáveis de ambiente / .env
  http.py              sessão HTTP com retentativas
sql/raw/               criação das tabelas da camada raw
tests/                 testes unitários, de integração e de ponta a ponta
scripts/               checagem ao vivo das APIs e exportação para CSV
.github/workflows/     CI: testes com um Postgres de serviço a cada push
```

## Autor

**Tiago Rodrigues Gregório** · Engenheiro de Computação (Inatel) · Gestão Financeira
