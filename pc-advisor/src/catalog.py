"""Carrega o catálogo de peças: especificações (CSV) + preços atuais (SQLite) + desempenho
(nota medida de benchmark OU prevista pelo modelo treinado)."""
import numpy as np
import pandas as pd

import config
from src import clustering, db, perf_model

NUMERIC = ["price_brl", "max_gpu_mm", "cores", "threads", "base_clock_ghz", "boost_clock_ghz",
           "l3_mb", "tdp_w", "vram_gb", "boost_clock_mhz", "shaders", "bus_bits",
           "release_year", "length_mm", "capacity_gb", "watts", "bench_score"]
TEXT = ["id", "category", "name", "vendor", "price_source", "price_date", "search_query",
        "must_include", "exclude_regex", "notes", "socket", "ram_type", "form_factor",
        "max_form_factor"]


def load_specs(path=None) -> pd.DataFrame:
    df = pd.read_csv(path or config.CATALOG_CSV)
    for c in NUMERIC:
        df[c] = pd.to_numeric(df[c], errors="coerce") if c in df else np.nan
    for c in TEXT:
        df[c] = df[c].fillna("").astype(str) if c in df else ""
    if df["id"].duplicated().any():
        dup = df.loc[df["id"].duplicated(), "id"].tolist()
        raise ValueError(f"IDs duplicados no catálogo: {dup}")
    return df


def apply_db_prices(df: pd.DataFrame, db_path=None) -> pd.DataFrame:
    """Sobrescreve preço/fonte/data com a coleta mais recente do banco (se houver)."""
    df = df.copy()
    con = db.connect(db_path)
    try:
        latest = db.latest_prices(con)
    finally:
        con.close()
    for i, row in df.iterrows():
        info = latest.get(row["id"])
        if info:
            df.at[i, "price_brl"] = info["price"]
            df.at[i, "price_source"] = info["source"]
            df.at[i, "price_date"] = info["date"]
    return df


def attach_perf(df: pd.DataFrame) -> pd.DataFrame:
    """Coluna 'perf': nota de benchmark medida (se existir) ou prevista pelo modelo."""
    df = df.copy()
    df["perf"] = np.nan
    df["perf_lo"] = np.nan
    df["perf_hi"] = np.nan
    df["perf_source"] = ""
    for kind in ("cpu", "gpu"):
        mask = df["category"] == kind
        measured = mask & df["bench_score"].notna()
        df.loc[measured, "perf"] = df.loc[measured, "bench_score"]
        df.loc[measured, "perf_lo"] = df.loc[measured, "bench_score"]   # medido: sem incerteza
        df.loc[measured, "perf_hi"] = df.loc[measured, "bench_score"]
        df.loc[measured, "perf_source"] = "medido"
        need = mask & df["bench_score"].isna()
        if need.any():
            bundle = perf_model.load(kind)
            lo, point, hi = perf_model.predict_interval(bundle, df.loc[need])
            df.loc[need, "perf"] = point
            df.loc[need, "perf_lo"] = lo
            df.loc[need, "perf_hi"] = hi
            df.loc[need, "perf_source"] = "previsto"
    return df


def load_catalog(use_db=True, db_path=None, specs_path=None) -> pd.DataFrame:
    df = load_specs(specs_path)
    if use_db:
        df = apply_db_prices(df, db_path)
    return clustering.assign_tiers(attach_perf(df))
