import numpy as np
import pandas as pd

from src import agent, clustering, engine, pareto, perf_model
from src.evaluate import independent_check, scale_catalog
from src.make_example_data import synthetic_cpu_train
from tests.helpers import make_catalog, make_catalog_df


# ------------------------------------------------------------------ K-Means: faixas
def test_faixas_sao_ordenadas_por_preco_dentro_de_cada_categoria():
    df = clustering.assign_tiers(make_catalog_df())
    for cat, g in df.groupby("category"):
        means = g.groupby("tier")["price_brl"].mean().sort_index()
        assert means.is_monotonic_increasing, cat
        assert (g["tier_label"] != "").all()


def test_categorias_pequenas_usam_ranking_e_grandes_usam_kmeans():
    df = clustering.assign_tiers(make_catalog_df())
    metodos = df.groupby("category")["tier_method"].first()
    assert metodos["cpu"].startswith("kmeans") and metodos["gpu"].startswith("kmeans")
    assert metodos["ssd"].startswith("ranking")


# ------------------------------------------------------------------ K-Means: redução da busca
def test_reducao_e_subconjunto_menor_e_continua_viavel():
    df = clustering.assign_tiers(make_catalog_df())
    red = clustering.reduce_parts(df, per_tier=1)
    assert set(red["id"]) <= set(df["id"]) and len(red) < len(df)
    cat = engine.Catalog(red)
    assert cat.cheapest is not None and engine.compat_errors(cat.cheapest) == []
    for budget in (4000, 7000, 12000):
        r = engine.solve(cat, budget, "gaming", "brute_force")
        assert r.ok and independent_check(r.build, budget) == []


def test_reducao_preserva_os_maximos_usados_na_normalizacao():
    df = clustering.assign_tiers(make_catalog_df())
    full, red = engine.Catalog(df), engine.Catalog(clustering.reduce_parts(df, per_tier=1))
    assert red.cpu_max == full.cpu_max and red.gpu_max == full.gpu_max


def test_catalogo_sintetico_ampliado_mantem_compatibilidade():
    big = clustering.assign_tiers(scale_catalog(make_catalog_df(with_bounds=True), 3))
    cat = engine.Catalog(big)
    assert sum(len(v) for v in cat.parts.values()) == 3 * 41
    r = engine.solve(cat, 8000, "video", "genetic")
    assert r.ok and independent_check(r.build, 8000) == []


# ------------------------------------------------------------------ incerteza e risco
def test_sem_intervalos_a_faixa_da_nota_colapsa_na_nota():
    cat = make_catalog()
    r = engine.solve(cat, 6000, "gaming", "brute_force")
    assert abs(r.score_range[0] - r.score) < 1e-9 and abs(r.score_range[1] - r.score) < 1e-9


def test_com_intervalos_a_faixa_tem_largura_e_limite_inferior_menor_que_superior():
    cat = make_catalog(with_bounds=True)
    r = engine.solve(cat, 6000, "gaming", "brute_force")
    assert r.score_range[0] < r.score_range[1]


def test_aversao_a_risco_melhora_o_pior_caso_e_nao_melhora_a_nota_central():
    cat = make_catalog(with_bounds=True)
    for profile in ("gaming", "video", "ia_local"):
        for budget in (5000, 8000, 12000):
            neutro = engine.solve(cat, budget, profile, "brute_force", risk_aversion=0.0)
            cauteloso = engine.solve(cat, budget, profile, "brute_force", risk_aversion=1.0)
            assert cauteloso.score_range[0] >= neutro.score_range[0] - 1e-9
            assert neutro.score >= cauteloso.score - 1e-9


# ------------------------------------------------------------------ Pareto
def test_fronteira_cresce_em_custo_e_em_nota_e_so_tem_montagens_validas():
    cat = make_catalog()
    front = pareto.pareto_front(cat, "gaming", n_budgets=20)
    assert len(front) >= 3
    costs, scores = [r.cost for r in front], [r.score for r in front]
    assert all(b > a for a, b in zip(costs, costs[1:]))
    assert all(b > a for a, b in zip(scores, scores[1:]))
    for r in front:
        assert independent_check(r.build, r.cost) == []


def test_opcoes_vem_da_fronteira_e_sao_ordenadas():
    front = pareto.pareto_front(make_catalog(), "video", n_budgets=20)
    opts = pareto.pick_options(front)
    ids = {tuple(r.build[c]["id"] for c in engine.ORDER) for r in front}
    for r in opts.values():
        assert tuple(r.build[c]["id"] for c in engine.ORDER) in ids
    assert opts["economica"].cost <= opts["equilibrada"].cost <= opts["maxima"].cost


def test_ferramenta_comparar_opcoes_devolve_tres_opcoes():
    out = agent.ToolBox(make_catalog()).run("comparar_opcoes", {"perfil": "gaming"})
    assert set(out["opcoes"]) == {"economica", "equilibrada", "maxima"}
    assert out["opcoes"]["maxima"]["custo_total_brl"] >= out["opcoes"]["economica"]["custo_total_brl"]


def test_ferramenta_montar_pc_aceita_evitar_risco():
    out = agent.ToolBox(make_catalog(with_bounds=True), method="brute_force").run(
        "montar_pc", {"orcamento_brl": 6000, "perfil": "gaming", "evitar_risco": True})
    assert "nota_faixa_provavel" in out and out["nota_faixa_provavel"][0] <= out["nota_faixa_provavel"][1]


# ------------------------------------------------------------------ modelo: MLP + intervalos conformais
def test_rede_neural_entra_na_comparacao_de_modelos():
    m = perf_model.train("cpu", df=synthetic_cpu_train(200), save=False, verbose=False)
    assert "rede_neural_mlp" in m["cv"] and m["cv"]["rede_neural_mlp"]["cv_r2"] > 0.5


def test_intervalo_conformal_cobre_perto_do_nominal_e_e_ordenado():
    cfg = perf_model.config.FEATURES["cpu"]
    df = synthetic_cpu_train(500, seed=7)
    X, y = df[cfg["num"] + cfg["cat"]], df["bench_score"].astype(float)
    X_tr, y_tr, X_te, y_te = X.iloc[:350], y.iloc[:350], X.iloc[350:], y.iloc[350:]
    iv = perf_model.fit_interval(cfg["num"], cfg["cat"], X_tr, y_tr)
    point = perf_model._wrap(cfg["num"], cfg["cat"],
                             perf_model.GradientBoostingRegressor(random_state=0)).fit(X_tr, y_tr).predict(X_te)
    lo, hi = perf_model._interval_from(iv, X_te, point)
    assert np.all(lo <= point) and np.all(point <= hi)
    cobertura = np.mean((y_te.values >= lo) & (y_te.values <= hi))
    assert cobertura >= 0.70, cobertura          # nominal = 0.80; tolerância por ter só 150 pontos
