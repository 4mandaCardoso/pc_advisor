"""Converte CSVs REAIS baixados (datasets de especificações + benchmarks) no formato que o
treino espera (data/train/<tipo>_train.csv).

O formato final precisa ter as colunas definidas em config.FEATURES (ex.: GPU: vendor,
vram_gb, tdp_w, boost_clock_mhz, shaders, bus_bits, release_year + bench_score).
Cada dataset usa nomes diferentes, então você informa o mapeamento com --rename.

Exemplo (GPU, com arquivos de especificações e de benchmarks separados):
  python -m src.prepare_training gpu \\
      --specs data/raw/gpu_specs.csv --bench data/raw/gpu_benchmarks.csv \\
      --id-col gpu_id --bench-name-col benchmark --bench-name "NOME_DO_BENCHMARK" \\
      --score-col score \\
      --rename "memory_gb=vram_gb,tdp=tdp_w,boost_mhz=boost_clock_mhz,cuda_cores=shaders,bus=bus_bits,year=release_year,manufacturer=vendor"

Exemplo (CPU, com nota de benchmark na mesma tabela):
  python -m src.prepare_training cpu --specs data/raw/cpus.csv \\
      --score-col cpumark --rename "cores_total=cores,..."

Descubra os nomes reais das colunas com: python -m src.inspect_csv arquivo.csv
"""
import argparse
import re

import pandas as pd

import config


def to_number(s: pd.Series) -> pd.Series:
    """Extrai o primeiro número de textos como '8 GB', '2,460 MHz', '115 W'."""
    if pd.api.types.is_numeric_dtype(s):
        return s
    cleaned = s.astype(str).str.replace(",", "", regex=False)
    return pd.to_numeric(cleaned.str.extract(r"([-+]?\d*\.?\d+)")[0], errors="coerce")


def parse_rename(text: str) -> dict:
    out = {}
    for pair in filter(None, (p.strip() for p in (text or "").split(","))):
        if "=" not in pair:
            raise SystemExit(f"--rename inválido perto de {pair!r}. Use antigo=novo,antigo2=novo2")
        a, b = pair.split("=", 1)
        out[a.strip()] = b.strip()
    return out


def prepare(kind, specs_path, bench_path=None, id_col=None, bench_name_col=None,
            bench_name=None, score_col="score", rename=None, verbose=True) -> pd.DataFrame:
    spec = config.FEATURES[kind]
    num, cat, target = spec["num"], spec["cat"], spec["target"]
    df = pd.read_csv(specs_path)

    if bench_path:
        b = pd.read_csv(bench_path)
        for col in (id_col, score_col) + ((bench_name_col,) if bench_name_col else ()):
            if col not in b.columns:
                raise SystemExit(f"Coluna {col!r} não existe no arquivo de benchmarks. "
                                 f"Colunas: {list(b.columns)}")
        if bench_name_col and bench_name:
            b = b[b[bench_name_col].astype(str) == bench_name]
            if b.empty:
                raise SystemExit(f"Nenhuma linha com {bench_name_col} == {bench_name!r}.")
        b = b.assign(**{score_col: to_number(b[score_col])})
        b = b.groupby(id_col, as_index=False)[score_col].mean()   # média se houver repetidos
        if id_col not in df.columns:
            raise SystemExit(f"Coluna {id_col!r} não existe no arquivo de especificações. "
                             f"Colunas: {list(df.columns)}")
        df = df.merge(b, on=id_col, how="inner")
        if verbose:
            print(f"Após juntar especificações e benchmarks: {len(df)} linhas")

    df = df.rename(columns={score_col: target, **(rename or {})})
    missing = [c for c in num + cat + [target] if c not in df.columns]
    if missing:
        raise SystemExit(f"Ainda faltam colunas após o mapeamento: {missing}\n"
                         f"Colunas disponíveis: {list(df.columns)}\nAjuste --rename.")
    out = df[num + cat + [target]].copy()
    for c in num + [target]:
        out[c] = to_number(out[c])
    for c in cat:
        out[c] = out[c].astype(str).str.strip().str.lower().replace({"nan": "desconhecido"})
    before = len(out)
    out = out.dropna(subset=[target])
    out = out[out[target] > 0]
    if verbose:
        print(f"Linhas com nota de benchmark válida: {len(out)} (de {before})")
        print("Valores vazios por coluna (%):")
        print((out.isna().mean() * 100).round(1).to_string())
        if len(out) < 100:
            print("ATENÇÃO: poucos dados (<100). O modelo ficará instável.")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["cpu", "gpu"])
    ap.add_argument("--specs", required=True)
    ap.add_argument("--bench")
    ap.add_argument("--id-col")
    ap.add_argument("--bench-name-col")
    ap.add_argument("--bench-name")
    ap.add_argument("--score-col", default="score")
    ap.add_argument("--rename", default="")
    args = ap.parse_args()
    if args.bench and not args.id_col:
        raise SystemExit("Com --bench é preciso informar --id-col.")
    out = prepare(args.kind, args.specs, args.bench, args.id_col, args.bench_name_col,
                  args.bench_name, args.score_col, parse_rename(args.rename))
    config.TRAIN_DIR.mkdir(parents=True, exist_ok=True)
    dest = config.TRAIN_DIR / f"{args.kind}_train.csv"
    out.to_csv(dest, index=False)
    print(f"\nSalvo: {dest}  ->  agora rode: python -m src.train {args.kind}")


if __name__ == "__main__":
    main()
