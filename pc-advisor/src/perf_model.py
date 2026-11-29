"""Modelo de desempenho: aprende a prever a NOTA DE BENCHMARK de uma CPU/GPU a partir das
especificações (núcleos, clock, VRAM, ...). É o componente "treinado por você".

Fluxo de treino (função `train`):
  1. lê data/train/<tipo>_train.csv (especificações + nota de benchmark real);
  2. separa 20% dos dados para TESTE (o modelo nunca vê esses dados durante a escolha);
  3. compara por validação cruzada (5 partes): baseline, Ridge, Random Forest,
     Gradient Boosting e REDE NEURAL (MLP);
  4. escolhe o de menor erro, mede o erro final no teste e compara com o baseline;
  5. calcula a importância de cada característica (permutação);
  6. treina INTERVALOS DE PREDIÇÃO com regressão quantílica + calibração conformal (CQR) e
     mede a cobertura real no teste;
  7. re-treina o vencedor com TODOS os dados e salva em models/<tipo>_perf.joblib.
"""
import json
import warnings

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor  # noqa: E402
from sklearn.dummy import DummyRegressor  # noqa: E402
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor  # noqa: E402
from sklearn.exceptions import ConvergenceWarning  # noqa: E402
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.linear_model import Ridge  # noqa: E402
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score  # noqa: E402
from sklearn.model_selection import KFold, cross_validate, train_test_split  # noqa: E402
from sklearn.neural_network import MLPRegressor  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import OneHotEncoder, StandardScaler  # noqa: E402

import config  # noqa: E402

warnings.filterwarnings("ignore", category=ConvergenceWarning)

INTERVAL_NOMINAL = 0.80   # as previsões devem cobrir ~80% dos valores reais


def _preprocessor(num, cat):
    num_pipe = Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())])
    cat_pipe = Pipeline([
        ("imp", SimpleImputer(strategy="constant", fill_value="desconhecido")),
        ("oh", OneHotEncoder(handle_unknown="ignore")),
    ])
    return ColumnTransformer([("num", num_pipe, num), ("cat", cat_pipe, cat)])


def _wrap(num, cat, regressor, scale_target=False):
    """Pré-processamento + regressor, com o alvo em escala log1p (notas de benchmark são muito
    assimétricas). A rede neural também padroniza o alvo (ela converge melhor assim)."""
    if scale_target:
        regressor = TransformedTargetRegressor(regressor=regressor, transformer=StandardScaler())
    pipe = Pipeline([("pre", _preprocessor(num, cat)), ("reg", regressor)])
    return TransformedTargetRegressor(regressor=pipe, func=np.log1p, inverse_func=np.expm1)


def _candidates(num, cat):
    return {
        "baseline_mediana": _wrap(num, cat, DummyRegressor(strategy="median")),
        "ridge": _wrap(num, cat, Ridge(alpha=1.0)),
        "random_forest": _wrap(num, cat, RandomForestRegressor(
            n_estimators=300, min_samples_leaf=2, random_state=config.SEED, n_jobs=-1)),
        "gradient_boosting": _wrap(num, cat, GradientBoostingRegressor(random_state=config.SEED)),
        "rede_neural_mlp": _wrap(num, cat, MLPRegressor(
            hidden_layer_sizes=(64, 32), alpha=1e-3, max_iter=3000, random_state=config.SEED),
            scale_target=True),
    }


def _regression_metrics(y_true, y_pred):
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)),
        "mape_pct": float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100),
    }


def model_path(kind):
    return config.MODELS_DIR / f"{kind}_perf.joblib"


# ----------------------------------------------------------------------------------------
# Intervalos de predição: regressão quantílica + calibração conformal (CQR)
# ----------------------------------------------------------------------------------------
def _quantile_model(num, cat, alpha):
    return _wrap(num, cat, GradientBoostingRegressor(
        loss="quantile", alpha=alpha, n_estimators=300, max_depth=3, learning_rate=0.05,
        random_state=config.SEED))


def fit_interval(num, cat, X, y, nominal=INTERVAL_NOMINAL, seed=config.SEED):
    """Treina quantis (1-nominal)/2 e (1+nominal)/2 em 75% dos dados e usa os 25% restantes
    para CALIBRAR a largura (conformalized quantile regression). Garante, sob a hipótese de que
    dados novos são parecidos com os de treino, cobertura >= nominal em média."""
    X_fit, X_cal, y_fit, y_cal = train_test_split(X, y, test_size=0.25, random_state=seed)
    a_lo, a_hi = (1 - nominal) / 2, (1 + nominal) / 2
    q_lo = _quantile_model(num, cat, a_lo).fit(X_fit, y_fit)
    q_hi = _quantile_model(num, cat, a_hi).fit(X_fit, y_fit)
    lo = np.log1p(np.clip(q_lo.predict(X_cal), 0, None))
    hi = np.log1p(np.clip(q_hi.predict(X_cal), 0, None))
    yl = np.log1p(y_cal.values)
    scores = np.maximum(lo - yl, yl - hi)                 # quanto o intervalo errou, em log
    n = len(scores)
    level = min(1.0, np.ceil((n + 1) * nominal) / n)
    qhat = float(np.quantile(scores, level, method="higher"))
    return {"lo": q_lo, "hi": q_hi, "qhat": qhat, "nominal": nominal}


def _interval_from(iv, X, point):
    lo = np.log1p(np.clip(iv["lo"].predict(X), 0, None)) - iv["qhat"]
    hi = np.log1p(np.clip(iv["hi"].predict(X), 0, None)) + iv["qhat"]
    lo, hi = np.expm1(lo), np.expm1(hi)
    return np.clip(np.minimum(lo, point), 0, None), np.maximum(hi, point)


def train(kind: str, df: pd.DataFrame = None, save: bool = True, verbose: bool = True) -> dict:
    """Treina e avalia o modelo de `kind` ('cpu' ou 'gpu'). Retorna o dicionário de métricas."""
    spec = config.FEATURES[kind]
    num, cat, target = spec["num"], spec["cat"], spec["target"]
    if df is None:
        path = config.TRAIN_DIR / f"{kind}_train.csv"
        if not path.exists():
            raise FileNotFoundError(f"Não achei {path}. Veja o passo 'dados de treino' do guia.")
        df = pd.read_csv(path)

    missing = [c for c in num + cat + [target] if c not in df.columns]
    if missing:
        raise ValueError(f"Faltam colunas no CSV de treino: {missing}")

    df = df.copy()
    for c in num + [target]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=[target])
    df = df[df[target] > 0]
    if len(df) < 30:
        raise ValueError(f"Poucos dados para treinar ({len(df)} linhas). Use pelo menos ~100.")

    X, y = df[num + cat], df[target].astype(float)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=config.SEED)
    cv = KFold(n_splits=5, shuffle=True, random_state=config.SEED)

    candidates = _candidates(num, cat)
    cv_results = {}
    for name, model in candidates.items():
        s = cross_validate(model, X_tr, y_tr, cv=cv,
                           scoring=("neg_mean_absolute_error", "r2"), n_jobs=1)
        cv_results[name] = {"cv_mae": float(-s["test_neg_mean_absolute_error"].mean()),
                            "cv_r2": float(s["test_r2"].mean())}
        if verbose:
            print(f"  [{kind}] {name:18s} CV MAE={cv_results[name]['cv_mae']:.1f}  "
                  f"R²={cv_results[name]['cv_r2']:.3f}")

    real = [n for n in cv_results if n != "baseline_mediana"]
    best = min(real, key=lambda n: cv_results[n]["cv_mae"])

    best_model = clone(candidates[best]).fit(X_tr, y_tr)
    pred_te = best_model.predict(X_te)
    test = _regression_metrics(y_te.values, pred_te)
    baseline = clone(candidates["baseline_mediana"]).fit(X_tr, y_tr)
    test_baseline = _regression_metrics(y_te.values, baseline.predict(X_te))

    imp = permutation_importance(best_model, X_te, y_te, n_repeats=10,
                                 random_state=config.SEED,
                                 scoring="neg_mean_absolute_error")
    importance = dict(sorted(
        {c: float(v) for c, v in zip(num + cat, imp.importances_mean)}.items(),
        key=lambda kv: -kv[1]))

    # Intervalo de predição: treina só com X_tr e mede a cobertura REAL no teste
    iv_eval = fit_interval(num, cat, X_tr, y_tr)
    lo_te, hi_te = _interval_from(iv_eval, X_te, pred_te)
    covered = (y_te.values >= lo_te) & (y_te.values <= hi_te)
    interval = {"nominal": INTERVAL_NOMINAL, "coverage_test": float(covered.mean()),
                "mean_relative_width": float(np.mean((hi_te - lo_te) / pred_te)),
                "qhat_log": iv_eval["qhat"]}

    metrics = {
        "kind": kind, "n_rows": int(len(df)), "n_train": int(len(X_tr)), "n_test": int(len(X_te)),
        "best_model": best, "cv": cv_results, "test": test, "test_baseline": test_baseline,
        "interval": interval, "permutation_importance_mae": importance,
    }
    if verbose:
        print(f"  [{kind}] MELHOR: {best} | teste: MAE={test['mae']:.1f} R²={test['r2']:.3f} "
              f"MAPE={test['mape_pct']:.1f}%  (baseline MAE={test_baseline['mae']:.1f})")
        print(f"  [{kind}] intervalo {INTERVAL_NOMINAL:.0%}: cobertura real no teste = "
              f"{interval['coverage_test']:.0%}, largura relativa média = "
              f"{interval['mean_relative_width']:.0%}")

    if save:
        config.MODELS_DIR.mkdir(exist_ok=True)
        config.RESULTS_DIR.mkdir(exist_ok=True)
        final = clone(candidates[best]).fit(X, y)  # re-treina com tudo
        iv_final = fit_interval(num, cat, X, y)
        joblib.dump({"model": final, "interval": iv_final, "kind": kind, "num": num, "cat": cat,
                     "target": target, "metrics": metrics}, model_path(kind))
        (config.RESULTS_DIR / f"model_metrics_{kind}.json").write_text(
            json.dumps(metrics, indent=2, ensure_ascii=False))
        _plot_pred_vs_real(kind, y_te.values, pred_te, lo_te, hi_te, best, test, interval)
    return metrics


def _plot_pred_vs_real(kind, y_true, y_pred, lo, hi, best, test, interval):
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    ax.errorbar(y_true, y_pred, yerr=[y_pred - lo, hi - y_pred], fmt="o", ms=3, alpha=0.5,
                elinewidth=0.6, label=f"previsão e intervalo {interval['nominal']:.0%}")
    lim = [min(y_true.min(), lo.min()), max(y_true.max(), hi.max())]
    ax.plot(lim, lim, "r--", lw=1, label="previsão perfeita")
    ax.set_xlabel("Nota de benchmark real (dados de teste)")
    ax.set_ylabel("Nota prevista pelo modelo")
    ax.set_title(f"{kind.upper()} - {best}\nR²={test['r2']:.2f}, MAPE={test['mape_pct']:.0f}%, "
                 f"cobertura={interval['coverage_test']:.0%}", fontsize=10)
    ax.legend()
    fig.tight_layout()
    fig.savefig(config.RESULTS_DIR / f"model_pred_vs_real_{kind}.png", dpi=150)
    plt.close(fig)


def coverage_experiment(kind: str, repeats: int = 15, nominal: float = INTERVAL_NOMINAL) -> dict:
    """Repete `repeats` vezes (divisões treino/teste diferentes) o treino do intervalo e mede a
    cobertura média no teste. Uma única divisão é ruidosa (poucos pontos de teste); a média
    sobre várias é a forma correta de checar se o intervalo cumpre o que promete."""
    spec = config.FEATURES[kind]
    num, cat, target = spec["num"], spec["cat"], spec["target"]
    df = pd.read_csv(config.TRAIN_DIR / f"{kind}_train.csv")
    for c in num + [target]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=[target])
    df = df[df[target] > 0]
    X, y = df[num + cat], df[target].astype(float)
    rows = []
    for r in range(repeats):
        X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=1000 + r)
        point = _wrap(num, cat, GradientBoostingRegressor(random_state=config.SEED)).fit(X_tr, y_tr)
        p = point.predict(X_te)
        iv = fit_interval(num, cat, X_tr, y_tr, nominal=nominal, seed=1000 + r)
        lo, hi = _interval_from(iv, X_te, p)
        raw_lo = np.log1p(np.clip(iv["lo"].predict(X_te), 0, None))
        raw_hi = np.log1p(np.clip(iv["hi"].predict(X_te), 0, None))
        raw_cov = float(np.mean((np.log1p(y_te.values) >= raw_lo) & (np.log1p(y_te.values) <= raw_hi)))
        rows.append({"rep": r, "coverage_conformal": float(np.mean((y_te.values >= lo) & (y_te.values <= hi))),
                     "coverage_sem_calibracao": raw_cov,
                     "largura_relativa": float(np.mean((hi - lo) / p))})
    out = pd.DataFrame(rows)
    out.to_csv(config.RESULTS_DIR / f"interval_coverage_{kind}.csv", index=False)
    return {"kind": kind, "nominal": nominal, "n_repeats": repeats,
            "coverage_conformal_mean": float(out["coverage_conformal"].mean()),
            "coverage_sem_calibracao_mean": float(out["coverage_sem_calibracao"].mean()),
            "mean_relative_width": float(out["largura_relativa"].mean())}


def load(kind: str) -> dict:
    path = model_path(kind)
    if not path.exists():
        raise FileNotFoundError(
            f"Modelo '{kind}' não encontrado em {path}. Rode: python -m src.train {kind}")
    return joblib.load(path)


def _frame(bundle, df):
    d = df.copy()
    for c in bundle["num"] + bundle["cat"]:
        if c not in d.columns:
            d[c] = np.nan
    for c in bundle["num"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    return d[bundle["num"] + bundle["cat"]]


def predict(bundle: dict, df: pd.DataFrame) -> np.ndarray:
    return bundle["model"].predict(_frame(bundle, df))


def predict_interval(bundle: dict, df: pd.DataFrame):
    """Retorna (limite_inferior, previsão, limite_superior). Se o modelo salvo for antigo e não
    tiver intervalo, devolve o ponto nas três posições."""
    X = _frame(bundle, df)
    point = bundle["model"].predict(X)
    if "interval" not in bundle:
        return point, point, point
    lo, hi = _interval_from(bundle["interval"], X, point)
    return lo, point, hi


if __name__ == "__main__":
    import sys
    kinds = sys.argv[1:] or ["gpu", "cpu"]
    for k in kinds:
        print(f"== Treinando modelo de {k.upper()} ==")
        train(k)
