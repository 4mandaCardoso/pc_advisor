"""Utilidades de teste: catálogo com desempenho determinístico (sem precisar de modelo treinado)."""
import numpy as np
import pandas as pd

from src import catalog as cat_mod
from src import engine
from src.make_example_data import build_catalog


def make_catalog_df(with_bounds=False, with_tiers=False):
    df = build_catalog()
    for c in cat_mod.NUMERIC:
        df[c] = pd.to_numeric(df[c], errors="coerce") if c in df else np.nan
    df["perf"] = np.nan
    cpu = df["category"] == "cpu"
    gpu = df["category"] == "gpu"
    df.loc[cpu, "perf"] = df.loc[cpu, "cores"] * df.loc[cpu, "boost_clock_ghz"] * 1000
    df.loc[gpu, "perf"] = df.loc[gpu, "shaders"] * df.loc[gpu, "boost_clock_mhz"] / 1000
    df["perf_source"] = "teste"
    if with_bounds:   # incertezas diferentes por peça (5%, 15% ou 30%), de forma determinística
        u = pd.Series([0.05, 0.15, 0.30] * (len(df) // 3 + 1))[: len(df)].values
        df["perf_lo"] = df["perf"] * (1 - u)
        df["perf_hi"] = df["perf"] * (1 + u)
    if with_tiers:
        from src import clustering
        df = clustering.assign_tiers(df)
    return df


def make_catalog(with_bounds=False, with_tiers=False):
    return engine.Catalog(make_catalog_df(with_bounds, with_tiers))
