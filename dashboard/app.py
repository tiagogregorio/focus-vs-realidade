"""Focus vs. Realidade: interactive dashboard (Streamlit).

Reads the Parquet files exported by the pipeline (`python -m focus_vs_realidade.pipeline --export`),
so it runs anywhere without a database.

    streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DATA_DIR = Path(os.getenv("FVR_DASHBOARD_DATA", Path(__file__).parent / "data"))
REPO_URL = "https://github.com/tiagogregorio/focus-vs-realidade"

LABELS = {
    "IPCA": "IPCA (inflação)",
    "Selic": "Selic (juros)",
    "Câmbio": "Câmbio (R$/US$)",
    "PIB Total": "PIB (crescimento)",
}
ERROR_UNIT = {"IPCA": "p.p.", "Selic": "p.p.", "PIB Total": "p.p.", "Câmbio": "R$"}
VALUE_UNIT = {"IPCA": "%", "Selic": "% a.a.", "PIB Total": "%", "Câmbio": "R$/US$"}
COLORS = {"Consenso": "#2563eb", "Top 5": "#f59e0b", "Realizado": "#22c55e"}
JANUARY = 11  # months_ahead for a survey made in January of the target year
MIN_TOP5_YEARS = 5  # below this, the Top 5 comparison is shown with a warning

st.set_page_config(page_title="Focus vs. Realidade", page_icon="📊", layout="wide")


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(DATA_DIR / f"{name}.parquet")


def load_metadata() -> dict:
    path = DATA_DIR / "metadata.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def fmt(value: float, indicator: str, signed: bool = False) -> str:
    """Brazilian number format: "1,20 p.p.", "+0,53 p.p.", "R$ 0,50", "+R$ 1,18"."""
    if pd.isna(value):
        return "–"
    sign = "-" if value < 0 else ("+" if signed and value > 0 else "")
    number = f"{abs(value):.2f}".replace(".", ",")
    return f"{sign}R$ {number}" if ERROR_UNIT[indicator] == "R$" else f"{sign}{number} p.p."


if not (DATA_DIR / "forecast_errors.parquet").exists():
    st.error(
        "Dados não encontrados. Rode `python -m focus_vs_realidade.pipeline --export` "
        "para gerar os arquivos em dashboard/data/."
    )
    st.stop()

errors = load("forecast_errors")
summary = load("year_summary")
duel = load("consensus_vs_top5")
meta = load_metadata()

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Filtros")
    indicator = st.selectbox(
        "Indicador",
        [ind for ind in LABELS if ind in set(errors["indicator"])],
        format_func=LABELS.get,
    )
    sources = st.multiselect("Fonte", ["Consenso", "Top 5"], default=["Consenso", "Top 5"])
    available_years = errors.loc[errors["indicator"] == indicator, "ref_year"]
    first_year, last_year = int(available_years.min()), int(available_years.max())
    year_range = st.slider("Anos", first_year, last_year, (first_year, last_year))
    st.caption(
        "**Consenso**: mediana de todas as instituições que responderam o Focus nos últimos 30 dias.  \n"
        "**Top 5**: mediana das 5 instituições que mais acertam no ranking de longo prazo do BCB."
    )

if not sources:
    st.warning("Escolha pelo menos uma fonte no menu lateral.")
    st.stop()

in_years = lambda df: df["ref_year"].between(*year_range)  # noqa: E731
err = errors[(errors["indicator"] == indicator) & errors["source"].isin(sources) & in_years(errors)]
summ = summary[(summary["indicator"] == indicator) & summary["source"].isin(sources) & in_years(summary)]
duel_f = duel[(duel["indicator"] == indicator) & in_years(duel)]
unit = ERROR_UNIT[indicator]
top5_years = errors.loc[(errors["indicator"] == indicator) & (errors["source"] == "Top 5"), "ref_year"].nunique()
top5_is_thin = "Top 5" in sources and top5_years < MIN_TOP5_YEARS
TOP5_WARNING = (
    f"O Top 5 tem só {top5_years} anos de projeções para {LABELS[indicator]}. "
    "Compare com cautela: com tão poucos anos, a diferença pode ser acaso."
)

# ---------------------------------------------------------------- header
st.title("Focus vs. Realidade")
st.markdown(
    "**Quanto o mercado erra quando prevê a economia brasileira?** Projeções do Boletim Focus (Banco Central) "
    "comparadas com o que de fato aconteceu."
)
if meta.get("last_focus_survey"):
    st.caption(f"Dados até a pesquisa Focus de {pd.to_datetime(meta['last_focus_survey']):%d/%m/%Y}.")

# KPIs: forecasts made in January of the target year
jan = err[err["months_ahead"] == JANUARY]
main_source = "Consenso" if "Consenso" in sources else sources[0]
jan_main = jan[jan["source"] == main_source]
cols = st.columns(4)
cols[0].metric(f"Erro médio em janeiro ({main_source})", fmt(jan_main["abs_error"].mean(), indicator),
               help="Média do erro absoluto das projeções feitas em janeiro do próprio ano.")
cols[1].metric("Viés médio em janeiro", fmt(jan_main["error"].mean(), indicator, signed=True),
               help="Realizado − projetado. Positivo: o mercado subestimou o indicador.")
if not jan_main.empty:
    worst = jan_main.loc[jan_main["abs_error"].idxmax()]
    cols[2].metric("Maior erro (janeiro)", f"{int(worst['ref_year'])}", fmt(worst["error"], indicator, signed=True),
                   delta_color="off")
cols[3].metric("Anos analisados", f"{jan_main['ref_year'].nunique()}")

tab_year, tab_month, tab_horizon, tab_duel, tab_about = st.tabs(
    ["Ano a ano", "Mês a mês", "Por antecedência", "Consenso × Top 5", "Metodologia"]
)

# ---------------------------------------------------------------- year by year
with tab_year:
    st.subheader("Erro da projeção feita em janeiro, ano a ano")
    st.caption(f"Realizado − projetado, em {unit}. Barras acima de zero: o mercado subestimou.")
    fig = px.bar(
        jan.sort_values("ref_year"), x="ref_year", y="error", color="source", barmode="group",
        color_discrete_map=COLORS, labels={"ref_year": "Ano", "error": f"Erro ({unit})", "source": "Fonte"},
        hover_data={"forecast": ":.2f", "realized": ":.2f"},
    )
    fig.add_hline(y=0, line_color="#9ca3af")
    st.plotly_chart(fig, width="stretch")

    table = summ.rename(columns={
        "source": "Fonte", "ref_year": "Ano", "forecast_jan_prev_year": "Previsto (jan. ano anterior)",
        "forecast_jan": "Previsto (jan.)", "realized": "Realizado", "error_jan": f"Erro jan. ({unit})",
    }).drop(columns=["indicator"]).sort_values(["Ano", "Fonte"], ascending=[False, True])
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in table.columns[2:]})

# ---------------------------------------------------------------- month by month
with tab_month:
    st.subheader("Como a projeção evoluiu até o resultado")
    years_available = sorted(err["ref_year"].unique(), reverse=True)
    if years_available:
        year = st.selectbox("Ano projetado", years_available, key="trajectory_year")
        path = err[err["ref_year"] == year].sort_values("survey_month")
        realized = path["realized"].iloc[0]
        fig = px.line(
            path, x="survey_month", y="forecast", color="source", markers=True, color_discrete_map=COLORS,
            labels={"survey_month": "Mês da pesquisa", "forecast": f"Projeção ({VALUE_UNIT[indicator]})",
                    "source": "Fonte"},
        )
        fig.add_hline(y=realized, line_dash="dash", line_width=2, line_color=COLORS["Realizado"],
                      annotation_text=f"Realizado: {realized:.2f}".replace(".", ","),
                      annotation_font_color=COLORS["Realizado"], annotation_position="top left")
        st.plotly_chart(fig, width="stretch")
        st.caption("Uma pesquisa por mês (a última do mês). A linha tracejada é o valor que de fato aconteceu.")

# ---------------------------------------------------------------- by horizon
with tab_horizon:
    st.subheader("Quanto antes, maior o erro?")
    if top5_is_thin:
        st.info(TOP5_WARNING)
    by_horizon = (
        err.groupby(["source", "months_ahead"], as_index=False)
        .agg(mae=("abs_error", "mean"), bias=("error", "mean"), years=("ref_year", "nunique"))
    )
    fig = px.line(
        by_horizon, x="months_ahead", y="mae", color="source", markers=True, color_discrete_map=COLORS,
        labels={"months_ahead": "Meses antes do fim do ano", "mae": f"Erro médio absoluto ({unit})",
                "source": "Fonte"},
        hover_data={"bias": ":.2f", "years": True},
    )
    fig.update_xaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch")
    st.caption("Eixo da esquerda para a direita: da projeção mais antiga até dezembro do próprio ano.")

# ---------------------------------------------------------------- consensus vs top 5
with tab_duel:
    st.subheader("Quem chegou mais perto: consenso ou Top 5?")
    if top5_years < MIN_TOP5_YEARS:
        st.info(TOP5_WARNING)
    if duel_f.empty:
        st.info("Não há comparações para este indicador no período escolhido.")
    else:
        share = duel_f["closer"].value_counts(normalize=True).mul(100)
        c1, c2, c3 = st.columns(3)
        c1.metric("Top 5 mais perto", f"{share.get('Top 5', 0):.0f}% dos meses")
        c2.metric("Consenso mais perto", f"{share.get('Consenso', 0):.0f}% dos meses")
        c3.metric("Empate", f"{share.get('Empate', 0):.0f}% dos meses")

        yearly = (
            duel_f.groupby("ref_year", as_index=False)
            .agg(Consenso=("consensus_abs_error", "mean"), **{"Top 5": ("top5_abs_error", "mean")})
            .melt(id_vars="ref_year", var_name="source", value_name="mae")
        )
        fig = px.bar(
            yearly, x="ref_year", y="mae", color="source", barmode="group", color_discrete_map=COLORS,
            labels={"ref_year": "Ano", "mae": f"Erro médio absoluto ({unit})", "source": "Fonte"},
        )
        st.plotly_chart(fig, width="stretch")
        st.caption(f"{len(duel_f)} comparações: mesmo indicador, mesmo ano projetado e mesmo mês de pesquisa.")

# ---------------------------------------------------------------- methodology
with tab_about:
    st.markdown(
        f"""
**Fontes:** APIs públicas do Banco Central — SGS (valores realizados) e Expectativas de Mercado / Focus (projeções).

**Valor realizado** (mesma definição que o Focus pede aos participantes):
- IPCA: acumulado em 12 meses em dezembro.
- Selic: meta na última observação do ano.
- Câmbio: média da PTAX de venda em dezembro desde 2021; último dia útil do ano até 2020.
- PIB: variação real anual (a primeira divulgação é revisada depois).

**Erro** = realizado − projetado. **Antecedência** = meses entre a pesquisa e dezembro do ano projetado.

Pipeline em Python + Postgres + SQL, com testes automatizados e CI. Código: [{REPO_URL}]({REPO_URL})

*Projeto educacional de engenharia de dados. Não é recomendação de investimento.*
"""
    )
