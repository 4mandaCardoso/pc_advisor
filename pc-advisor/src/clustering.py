"""K-Means aplicado às peças: (1) define FAIXAS (entrada / intermediária / topo) e
(2) REDUZ o catálogo antes da busca (um algoritmo de aprendizado alimentando o outro).

Uso 1 - faixas: dentro de cada categoria, agrupa as peças por (log do preço, log da
  especificação principal). O número de grupos k (2 a 4) é escolhido pelo índice de silhueta.
  Categorias com poucas peças (< 6) usam faixas por posição no ranking de preço.

Uso 2 - redução: em catálogos grandes a busca exaustiva explode. `reduce_parts` mantém, por
  categoria, só as peças mais promissoras de cada faixa (maior desempenho por real) e as
  extremas de cada "grupo de compatibilidade" (soquete, tipo de RAM, formato). É uma HEURÍSTICA:
  não garante o ótimo, então o ganho de velocidade e a perda de qualidade são MEDIDOS em
  src/evaluate.py.
"""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

import config

SPEC_COL = {"cpu": "perf", "gpu": "perf", "ram": "capacity_gb", "ssd": "capacity_gb",
            "psu": "watts", "case": "max_gpu_mm", "motherboard": None}
COMPAT_COLS = {"cpu": ["socket"], "motherboard": ["socket", "ram_type", "form_factor"],
               "ram": ["ram_type"], "gpu": [], "case": ["max_form_factor"], "psu": [], "ssd": []}
LABELS = {1: ["única"], 2: ["básica", "avançada"], 3: ["entrada", "intermediária", "topo"],
          4: ["entrada", "intermediária", "alta", "topo"]}


def _features(sub: pd.DataFrame, spec):
    cols = [np.log(sub["price_brl"].astype(float).values)]
    if spec:
        cols.append(np.log(sub[spec].astype(float).clip(lower=1e-9).values))
    return StandardScaler().fit_transform(np.column_stack(cols))


def choose_k(X, kmin=2, kmax=4, seed=config.SEED):
    """Escolhe k pelo maior índice de silhueta. Retorna (k, silhueta)."""
    best_k, best_s = None, -1.0
    for k in range(kmin, min(kmax, len(X) - 1) + 1):
        labels = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(X)
        if len(set(labels)) < 2:
            continue
        s = silhouette_score(X, labels)
        if s > best_s:
            best_k, best_s = k, s
    return best_k, best_s


def assign_tiers(df: pd.DataFrame, seed=config.SEED, min_parts_kmeans=6) -> pd.DataFrame:
    """Adiciona as colunas `tier` (0 = mais barata), `tier_label` e `tier_method`."""
    df = df.copy()
    df["tier"] = 0
    df["tier_label"] = ""
    df["tier_method"] = ""
    for cat, sub in df.groupby("category"):
        sub = sub[sub["price_brl"].notna() & (sub["price_brl"] > 0)]
        if cat in ("cpu", "gpu"):
            sub = sub[sub["perf"].notna()]
        n = len(sub)
        if n == 0:
            continue
        if n >= min_parts_kmeans:
            X = _features(sub, SPEC_COL.get(cat))
            k, _ = choose_k(X, seed=seed)
            if k is not None:
                km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(X)
                price_mean = pd.Series(sub["price_brl"].values).groupby(km.labels_).mean()
                order = {c: r for r, c in enumerate(price_mean.sort_values().index)}
                tiers = np.array([order[c] for c in km.labels_])
                method = f"kmeans(k={k})"
            else:
                k, tiers, method = 1, np.zeros(n, dtype=int), "unico"
        else:
            k = min(3, n)
            ranks = sub["price_brl"].rank(method="first").values
            tiers = np.floor((ranks - 1) * k / n).astype(int)
            method = f"ranking(k={k})"
        df.loc[sub.index, "tier"] = tiers
        df.loc[sub.index, "tier_label"] = [LABELS[k][t] for t in tiers]
        df.loc[sub.index, "tier_method"] = method
    return df


def reduce_parts(df: pd.DataFrame, per_tier: int = 2) -> pd.DataFrame:
    """Reduz o catálogo mantendo diversidade. Exige as colunas de `assign_tiers`.

    Mantém, em cada categoria: (a) as `per_tier` peças de maior (especificação / preço) de
    cada faixa; (b) em cada grupo de compatibilidade, a mais barata e a de maior especificação;
    (c) a placa de vídeo mais curta (para caber em gabinetes pequenos)."""
    keep = set()
    for cat, g in df.groupby("category"):
        g = g[g["price_brl"].notna() & (g["price_brl"] > 0)].copy()
        spec = SPEC_COL.get(cat)
        if spec:
            g = g[g[spec].notna()]
            g["_value"] = g[spec].astype(float) / g["price_brl"].astype(float)
        else:
            g["_value"] = 1.0 / g["price_brl"].astype(float)
        for _, gt in g.groupby("tier"):
            keep.update(gt.nlargest(per_tier, "_value")["id"])
        cols = COMPAT_COLS.get(cat, [])
        for _, gk in (g.groupby(cols) if cols else [(None, g)]):
            keep.add(gk.loc[gk["price_brl"].idxmin(), "id"])
            if spec:
                keep.add(gk.loc[gk[spec].idxmax(), "id"])
        if cat == "gpu" and "length_mm" in g and g["length_mm"].notna().any():
            keep.add(g.loc[g["length_mm"].idxmin(), "id"])
    return df[df["id"].isin(keep)].copy()
