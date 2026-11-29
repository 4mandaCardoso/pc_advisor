"""Interface web (Streamlit). Rode com:  streamlit run app.py"""

import pandas as pd
import streamlit as st

import config
from src.cart_ui import render_carts
from src.chat_ui import STYLE, render_chat
from src import catalog as cat_mod
from src import db, engine, pareto
from src.profiles import PROFILES

st.set_page_config(page_title="PC Advisor", page_icon="🖥️", layout="wide")


@st.cache_resource
def get_catalog():
    return engine.Catalog(cat_mod.load_catalog())


try:
    CATALOG = get_catalog()
except FileNotFoundError as e:
    st.error(f"{e}\n\nTreine os modelos primeiro (veja o passo a passo).")
    st.stop()

page = st.sidebar.radio("PC Advisor", ["Agente", "Carrinhos", "Montador", "Comparar opções", "Histórico de preços"])
if page == "Agente":
    st.html(STYLE)
    render_chat(CATALOG)
else:
    st.title(page)
    if page == "Carrinhos":
        render_carts(CATALOG)

# ----------------------------------------------------------------------------- Montador
if page == "Montador":
    min_cost = engine.build_cost(CATALOG.cheapest)
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("Orçamento (R$)", min_value=0.0, value=max(6000.0, min_cost),
                             step=100.0)
    profile = c2.selectbox("Uso principal", list(PROFILES),
                           format_func=lambda k: PROFILES[k]["label"])
    method = c3.selectbox("Algoritmo de busca", list(engine.METHODS), index=3)

    cautious = st.checkbox("Evitar risco: priorizar o pior cenário da nota (a nota prevista tem incerteza)")

    if st.button("Montar PC", type="primary"):
        r = engine.solve(CATALOG, budget, profile, method, risk_aversion=0.7 if cautious else 0.0)
        if not r.ok:
            st.error(r.message)
        else:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Custo total", engine.brl(r.cost))
            m2.metric(f"Nota ({PROFILES[profile]['label']})", f"{r.score:.1f} / 100",
                      help=f"Faixa provável (incerteza do modelo): {r.score_range[0]:.0f} a "
                           f"{r.score_range[1]:.0f}")
            m2.caption(f"faixa provável: {r.score_range[0]:.0f} a {r.score_range[1]:.0f}")
            m3.metric("Faixa", engine.tier(r.score))
            m4.metric("Tempo de busca", f"{r.seconds * 1000:.0f} ms")

            rows = []
            for cat in config.CATEGORIES:
                p = r.build[cat]
                rows.append({"Categoria": config.CATEGORY_LABELS[cat], "Peça": p["name"],
                             "Faixa (K-Means)": p.get("tier_label", ""),
                             "Preço": engine.brl(p["price_brl"]),
                             "Fonte do preço": p.get("price_source", ""),
                             "Desempenho": (f"{p['perf']:.0f} ({p['perf_source']})"
                                            if cat in ("cpu", "gpu") else "")})
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

            cA, cB = st.columns(2)
            cA.subheader("Nota desta máquina por tipo de uso")
            cA.bar_chart(pd.Series({PROFILES[k]["label"]: v
                                    for k, v in r.scores_by_profile.items()}))
            cB.subheader("Componentes da nota (0 a 1)")
            cB.bar_chart(pd.Series(r.components))
            st.caption(f"Equilíbrio CPU/GPU: {r.balance:.2f} (1 = equilibrado; valores baixos "
                       "indicam gargalo).")
            for w in r.warnings:
                st.warning(w)

# ----------------------------------------------------------------------------- Pareto
if page == "Comparar opções":
    st.write("Sem orçamento definido? Veja a **fronteira de Pareto**: todas as montagens em que "
             "não existe outra mais barata e melhor ao mesmo tempo.")
    prof_p = st.selectbox("Uso principal ", list(PROFILES), key="prof_pareto",
                          format_func=lambda k: PROFILES[k]["label"])
    if st.button("Calcular fronteira"):
        front = pareto.pareto_front(CATALOG, prof_p)
        opts = pareto.pick_options(front)
        st.line_chart(pd.DataFrame({"Custo (R$)": [r.cost for r in front],
                                    "Nota": [r.score for r in front]}).set_index("Custo (R$)"))
        for name, r in opts.items():
            with st.expander(f"{name.capitalize()}: {engine.brl(r.cost)} - nota {r.score:.1f} "
                             f"(faixa {r.score_range[0]:.0f}-{r.score_range[1]:.0f})"):
                st.table(pd.DataFrame([{"Categoria": config.CATEGORY_LABELS[c],
                                        "Peça": r.build[c]["name"],
                                        "Preço": engine.brl(r.build[c]["price_brl"])}
                                       for c in config.CATEGORIES]))

# ----------------------------------------------------------------------------- Preços
if page == "Histórico de preços":
    con = db.connect()
    ids = CATALOG.df["id"].tolist()
    pid = st.selectbox("Peça", ids)
    hist = db.price_history(con, pid)
    con.close()
    if not hist:
        st.info("Ainda não há histórico para esta peça. Rode `python -m src.update_prices` "
                "(ou `--from-csv`) periodicamente para acumular dados.")
    else:
        h = pd.DataFrame(hist)
        h["collected_at"] = pd.to_datetime(h["collected_at"])
        st.line_chart(h.set_index("collected_at")["price_brl"])
        st.dataframe(h, hide_index=True)
