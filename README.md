# Focus vs. Realidade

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
| [Expectativas de Mercado – Focus](https://dadosabertos.bcb.gov.br/dataset/expectativas-mercado) | Projeções anuais (média, mediana, desvio, nº de respondentes) | API OData pública, sem chave |

## Status

- [x] Estrutura do repositório e empacotamento (`pyproject.toml`, layout `src/`)
- [x] Extração do SGS com janelas de 10 anos (limite da API) e retentativas
- [x] Extração do Focus com paginação OData e validação de esquema
- [x] Testes automatizados sem acesso à rede (pytest + respostas simuladas)
- [ ] Carga no Postgres (Docker)
- [ ] Modelagem em SQL e métricas de erro
- [ ] Dashboard em Streamlit, publicado online
- [ ] Versão na AWS (S3 + Glue + Athena)

## Como rodar (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

pytest                               # testes (não acessam a internet)
python scripts/smoke_test_api.py     # checagem ao vivo nas APIs do BCB
```

## Estrutura

```
src/focus_vs_realidade/
  http.py              sessão HTTP com retentativas
  extract/sgs.py       indicadores realizados (SGS)
  extract/focus.py     expectativas do Focus (OData)
tests/                 testes com dados de exemplo em tests/fixtures
scripts/               utilitários (checagem ao vivo das APIs)
```

## Autor

**Tiago Rodrigues Gregório** · Engenheiro de Computação (Inatel) · Gestão Financeira
