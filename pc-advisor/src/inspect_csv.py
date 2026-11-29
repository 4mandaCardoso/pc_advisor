"""Mostra colunas, tipos e % de valores vazios de um CSV. Use antes de mapear colunas.

Uso: python -m src.inspect_csv data/raw/arquivo.csv
"""
import sys

import pandas as pd

if __name__ == "__main__":
    df = pd.read_csv(sys.argv[1])
    print(f"{len(df)} linhas, {len(df.columns)} colunas\n")
    info = pd.DataFrame({"tipo": df.dtypes.astype(str),
                         "vazios_%": (df.isna().mean() * 100).round(1),
                         "exemplo": df.iloc[0].astype(str).str[:40]})
    print(info.to_string())
