"""Avaliação do motor de montagem. Gera tabelas e gráficos em results/.

Experimento A - CORREÇÃO: gera N pedidos aleatórios (orçamento, perfil, método) e confere,
   com um verificador independente, que NENHUMA montagem sai incompatível ou acima do orçamento.
Experimento B - QUALIDADE DA BUSCA: compara cada algoritmo com a solução ótima (força bruta)
   e com um baseline aleatório, em vários orçamentos e perfis. Métrica: "gap" = quanto a
   nota-objetivo fica abaixo da ótima, em %, e o tempo de execução.

Experimento C - INCERTEZA: cobertura real dos intervalos de predição do modelo (várias divisões
   treino/teste) e o efeito da "aversão a risco" na montagem (nota central x pior caso).
Experimento D - K-MEANS ALIMENTANDO A BUSCA: em um catálogo grande (sintético), compara a busca no
   catálogo completo com a busca no catálogo reduzido por K-Means: tempo x perda de qualidade.
Experimento E - PARETO: fronteira custo x nota de cada perfil (gráfico).

Uso: python -m src.evaluate [--n 300] [--seeds 5] [--quick]
"""
import argparse
import random
import time

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import config  # noqa: E402
from src import catalog as cat_mod  # noqa: E402
from src import clustering, engine, pareto, perf_model  # noqa: E402
from src.profiles import PROFILES  # noqa: E402

BUDGETS = [3500, 4000, 5000, 6000, 8000, 10000, 12000, 15000]
HEURISTICS = ["greedy", "hill_climb", "genetic"]


def independent_check(build, budget):
    """Verificador independente do motor (reescreve as regras do zero, sem usar engine.RULES)."""
    errs = []
    c, m, r, g, cs, p = (build[k] for k in ("cpu", "motherboard", "ram", "gpu", "case", "psu"))
    if c["socket"] != m["socket"]:
        errs.append("socket")
    if m["ram_type"] != r["ram_type"]:
        errs.append("ram")
    if g["length_mm"] > cs["max_gpu_mm"]:
        errs.append("gpu_length")
    rank = {"matx": 1, "atx": 2}
    if rank[m["form_factor"]] > rank[cs["max_form_factor"]]:
        errs.append("form_factor")
    if p["watts"] < config.PSU_HEADROOM * (c["tdp_w"] + g["tdp_w"] + config.BASE_SYSTEM_W):
        errs.append("psu")
    if sum(x["price_brl"] for x in build.values()) > budget + 1e-6:
        errs.append("budget")
    if set(build) != set(config.CATEGORIES):
        errs.append("missing_category")
    return errs


def experiment_correctness(catalog, n=300, seed=0):
    rng = random.Random(seed)
    methods = list(engine.METHODS)
    rows = []
    for i in range(n):
        budget = rng.uniform(2500, 16000)
        profile = rng.choice(list(PROFILES))
        method = rng.choice(methods)
        r = engine.solve(catalog, budget, profile, method, seed=i)
        if not r.ok:
            status = "orcamento_insuficiente" if budget < engine.build_cost(catalog.cheapest) \
                else "falha_inesperada"
            rows.append({"i": i, "budget": budget, "profile": profile, "method": method,
                         "status": status, "errors": ""})
        else:
            errs = independent_check(r.build, budget)
            rows.append({"i": i, "budget": budget, "profile": profile, "method": method,
                         "status": "ok" if not errs else "INVALIDA", "errors": ",".join(errs)})
    return pd.DataFrame(rows)


def experiment_search(catalog, seeds=5, n_random=30):
    rows = []
    for profile in PROFILES:
        for budget in BUDGETS:
            if budget < engine.build_cost(catalog.cheapest):
                continue
            problem = engine.Problem(catalog, budget, profile)
            t0 = time.perf_counter()
            opt = engine.brute_force(problem)
            t_opt = time.perf_counter() - t0
            opt_obj = problem.objective(opt)
            rows.append({"profile": profile, "budget": budget, "method": "otimo_forca_bruta",
                         "objective": opt_obj, "gap_pct": 0.0, "seconds": t_opt})
            for m in HEURISTICS:
                objs, secs = [], []
                for s in range(seeds if m != "greedy" else 1):   # greedy é determinístico
                    rng = random.Random(s)
                    t0 = time.perf_counter()
                    b = engine.METHODS[m](problem, rng)
                    secs.append(time.perf_counter() - t0)
                    objs.append(problem.objective(b))
                o = float(np.mean(objs))
                rows.append({"profile": profile, "budget": budget, "method": m, "objective": o,
                             "gap_pct": 100 * (opt_obj - o) / opt_obj,
                             "seconds": float(np.mean(secs))})
            rng = random.Random(123)
            objs = [problem.objective(engine.random_feasible(problem, rng))
                    for _ in range(n_random)]
            o = float(np.mean(objs))
            rows.append({"profile": profile, "budget": budget, "method": "baseline_aleatorio",
                         "objective": o, "gap_pct": 100 * (opt_obj - o) / opt_obj, "seconds": 0.0})
    return pd.DataFrame(rows)


def plot_search(df):
    order = ["greedy", "hill_climb", "genetic", "baseline_aleatorio"]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for m in order:
        s = df[df.method == m].groupby("budget")["gap_pct"].mean()
        ax.plot(s.index, s.values, marker="o", label=m)
    ax.set_xlabel("Orçamento (R$)")
    ax.set_ylabel("Gap médio para a solução ótima (%)  - menor é melhor")
    ax.set_title("Qualidade dos algoritmos de busca (média dos 4 perfis)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(config.RESULTS_DIR / "search_gap.png", dpi=150)
    plt.close(fig)


# ----------------------------------------------------------------------------------------
# Experimento C: incerteza
# ----------------------------------------------------------------------------------------
def experiment_risk(catalog, risk=0.7):
    rows = []
    for profile in PROFILES:
        prof = PROFILES[profile]
        for budget in BUDGETS:
            if budget < engine.build_cost(catalog.cheapest):
                continue
            out = {}
            for ra in (0.0, risk):
                r = engine.solve(catalog, budget, profile, "brute_force", risk_aversion=ra)
                out[ra] = (r.score, r.score_range[0], r.cost)
            rows.append({"profile": profile, "budget": budget,
                         "nota_central_sem_risco": out[0.0][0], "pior_caso_sem_risco": out[0.0][1],
                         "nota_central_com_risco": out[risk][0], "pior_caso_com_risco": out[risk][1],
                         "custo_sem_risco": out[0.0][2], "custo_com_risco": out[risk][2]})
    df = pd.DataFrame(rows)
    df["perda_central"] = df["nota_central_sem_risco"] - df["nota_central_com_risco"]
    df["ganho_pior_caso"] = df["pior_caso_com_risco"] - df["pior_caso_sem_risco"]
    return df


# ----------------------------------------------------------------------------------------
# Experimento D: K-Means reduzindo o espaço de busca (catálogo sintético ampliado)
# ----------------------------------------------------------------------------------------
def scale_catalog(df, factor=3, seed=0):
    """Cria um catálogo MAIOR e SINTÉTICO só para testar escalabilidade: clona cada peça
    `factor`-1 vezes com preço e desempenho levemente perturbados (compatibilidade idêntica)."""
    rng = np.random.default_rng(seed)
    parts = [df]
    for k in range(1, factor):
        c = df.copy()
        c["id"] = c["id"] + f"__v{k}"
        c["name"] = c["name"] + f" (var. {k})"
        c["price_brl"] = (c["price_brl"] * rng.uniform(0.85, 1.25, len(c))).round(0)
        f = rng.uniform(0.9, 1.1, len(c))
        for col in ("perf", "perf_lo", "perf_hi"):
            if col in c:
                c[col] = c[col] * f
        parts.append(c)
    return pd.concat(parts, ignore_index=True)


def experiment_reduction(base_df, factor=3, seeds=3, per_tiers=(1, 2, 3)):
    big = clustering.assign_tiers(scale_catalog(base_df, factor))
    variants = {"completo": engine.Catalog(big)}
    for m in per_tiers:
        variants[f"reduzido_{m}_por_faixa"] = engine.Catalog(clustering.reduce_parts(big, m))
    full = variants["completo"]
    sizes = {k: sum(len(v) for v in c.parts.values()) for k, c in variants.items()}
    rows = []
    for profile in ("gaming", "video", "programacao"):
        for budget in (5000, 8000, 12000):
            ref = engine.Problem(full, budget, profile)      # objetivo avaliado SEMPRE no completo
            found = []
            for vname, cat in variants.items():
                prob = engine.Problem(cat, budget, profile)
                methods = ["hill_climb", "genetic"] + ([] if vname == "completo" else ["brute_force"])
                for m in methods:
                    for sd in range(1 if m == "brute_force" else seeds):
                        t0 = time.perf_counter()
                        b = engine.METHODS[m](prob, random.Random(sd))
                        secs = time.perf_counter() - t0
                        if b is None:
                            continue
                        found.append({"profile": profile, "budget": budget, "catalogo": vname,
                                      "n_pecas": sizes[vname], "method": m, "seconds": secs,
                                      "objective": ref.objective(b)})
            best_known = max(f["objective"] for f in found)
            for f in found:
                f["gap_vs_melhor_conhecido_pct"] = 100 * (best_known - f["objective"]) / best_known
            rows += found
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------
# Experimento E: Pareto
# ----------------------------------------------------------------------------------------
def experiment_pareto(catalog):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    rows = []
    for profile in PROFILES:
        front = pareto.pareto_front(catalog, profile)
        ax.step([r.cost for r in front], [r.score for r in front], where="post", marker="o",
                ms=3, label=PROFILES[profile]["label"])
        for opt, r in pareto.pick_options(front).items():
            rows.append({"profile": profile, "opcao": opt, "custo": r.cost, "nota": r.score})
    ax.set_xlabel("Custo (R$)")
    ax.set_ylabel("Nota do perfil (0-100)")
    ax.set_title("Fronteira de Pareto: custo x desempenho")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(config.RESULTS_DIR / "pareto_front.png", dpi=150)
    plt.close(fig)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300, help="pedidos aleatórios no experimento A")
    ap.add_argument("--seeds", type=int, default=5, help="sementes por método estocástico")
    ap.add_argument("--quick", action="store_true",
                    help="pula os experimentos lentos (cobertura dos intervalos e K-Means em escala)")
    args = ap.parse_args()
    config.RESULTS_DIR.mkdir(exist_ok=True)
    base_df = cat_mod.load_catalog()
    catalog = engine.Catalog(base_df)
    print(f"Catálogo: {sum(len(v) for v in catalog.parts.values())} peças com preço e desempenho.")

    print(f"\n== Experimento A: correção em {args.n} pedidos aleatórios ==")
    a = experiment_correctness(catalog, args.n)
    a.to_csv(config.RESULTS_DIR / "correctness.csv", index=False)
    print(a["status"].value_counts().to_string())
    valid = a[a.status.isin(["ok", "INVALIDA"])]
    if len(valid):
        print(f"Montagens válidas: {(valid.status == 'ok').mean() * 100:.1f}% de {len(valid)}")

    print("\n== Experimento B: algoritmos de busca vs. solução ótima ==")
    b = experiment_search(catalog, args.seeds)
    b.to_csv(config.RESULTS_DIR / "search_comparison.csv", index=False)
    summary = (b.groupby("method")[["gap_pct", "seconds"]].mean()
               .rename(columns={"gap_pct": "gap_medio_%", "seconds": "tempo_medio_s"})
               .sort_values("gap_medio_%"))
    print(summary.round(3).to_string())
    summary.round(4).to_csv(config.RESULTS_DIR / "search_summary.csv")
    plot_search(b)

    print("\n== Experimento C1: aversão a risco (nota central x pior caso) ==")
    rk = experiment_risk(catalog)
    rk.to_csv(config.RESULTS_DIR / "risk_tradeoff.csv", index=False)
    print(f"Perda média da nota central: {rk['perda_central'].mean():.2f} pontos | "
          f"ganho médio do pior caso: {rk['ganho_pior_caso'].mean():.2f} pontos")

    print("\n== Experimento E: fronteira de Pareto ==")
    opts = experiment_pareto(catalog)
    opts.to_csv(config.RESULTS_DIR / "pareto_options.csv", index=False)
    print(opts.round(1).to_string(index=False))

    if not args.quick:
        print("\n== Experimento C2: cobertura dos intervalos de predição (várias divisões) ==")
        cov = []
        for kind in ("gpu", "cpu"):
            try:
                c = perf_model.coverage_experiment(kind, repeats=10)
                cov.append(c)
                print(f"  {kind}: nominal {c['nominal']:.0%} | com calibração conformal "
                      f"{c['coverage_conformal_mean']:.0%} | sem calibração "
                      f"{c['coverage_sem_calibracao_mean']:.0%} | largura relativa "
                      f"{c['mean_relative_width']:.0%}")
            except FileNotFoundError as e:
                print(f"  {kind}: pulado ({e})")
        (config.RESULTS_DIR / "interval_coverage_summary.json").write_text(
            __import__("json").dumps(cov, indent=2))

        print("\n== Experimento D: K-Means reduzindo a busca (catálogo sintético ampliado) ==")
        d = experiment_reduction(base_df)
        d.to_csv(config.RESULTS_DIR / "search_reduction.csv", index=False)
        sm = (d.groupby(["catalogo", "method"])
              .agg(n_pecas=("n_pecas", "first"), gap_medio_pct=("gap_vs_melhor_conhecido_pct", "mean"),
                   tempo_medio_s=("seconds", "mean")).round(3))
        print(sm.to_string())
    print(f"\nArquivos em {config.RESULTS_DIR}/")


if __name__ == "__main__":
    main()
