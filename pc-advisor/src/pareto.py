"""Fronteira de Pareto custo x desempenho (otimização multiobjetivo).

Em vez de exigir um orçamento, mostramos TODAS as montagens "não dominadas": aquelas em que
não existe outra mais barata E melhor ao mesmo tempo. Dela escolhemos 3 opções:
  - econômica   : melhor montagem dentro de 20% da faixa de custo da fronteira;
  - equilibrada : melhor montagem dentro de 50% da faixa;
  - máxima      : a de maior nota do catálogo.
Cada ponto da fronteira é obtido resolvendo o problema de montagem para vários orçamentos.
"""
import time

import numpy as np

from src import engine


def pareto_front(catalog, profile_name, weights=None, price_sensitivity=0.0, n_budgets=30,
                 method="hill_climb", seed=0, risk_aversion=0.0):
    lo = engine.build_cost(catalog.cheapest)
    hi = sum(max(p["price_brl"] for p in catalog.parts[c]) for c in engine.ORDER)
    seen = {}
    for b in np.linspace(lo, hi, n_budgets):
        r = engine.solve(catalog, float(b), profile_name, method, weights, price_sensitivity,
                         seed, risk_aversion)
        if r.ok:
            key = tuple(r.build[c]["id"] for c in engine.ORDER)
            seen.setdefault(key, r)
    pts = sorted(seen.values(), key=lambda r: (r.cost, -r.score))
    front, best = [], -np.inf
    for r in pts:                       # custo crescente: só entra quem melhora a nota
        if r.score > best + 1e-9:
            front.append(r)
            best = r.score
    return front


def pick_options(front, fractions=(0.20, 0.50)):
    """3 opções em pontos fixos da faixa de custo da fronteira (critério simples e transparente):
    econômica = melhor montagem até 20% da faixa; equilibrada = até 50%; máxima = a de maior nota.
    (Um critério de "joelho da curva" foi testado e ficou instável: um único ponto extremo, com
    todas as peças de topo, distorce a normalização.)"""
    if not front:
        return {}
    lo, hi = front[0].cost, front[-1].cost

    def at(frac):
        budget = lo + frac * (hi - lo)
        return [r for r in front if r.cost <= budget + 1e-9][-1]   # front é crescente em custo

    return {"economica": at(fractions[0]), "equilibrada": at(fractions[1]), "maxima": front[-1]}


def options_with_budget(problem):
    """Seleciona opções distintas da fronteira encontrada com busca por poda."""
    start = time.perf_counter()
    by_cost = {}
    limited = False
    try:
        for build in engine.enumerate_builds(problem):
            cost = round(problem.cost(build), 2)
            score = problem.score(build)
            if cost not in by_cost or score > by_cost[cost][0]:
                by_cost[cost] = score, build
    except engine.SearchLimit:
        limited = True

    front, best = [], -np.inf
    for cost, (score, build) in sorted(by_cost.items()):
        if score > best + 1e-9:
            front.append((cost, build))
            best = score
    if not front:
        return {}, limited

    choices = {"economica": front[0][1]}
    if len(front) >= 3:
        midpoint = (front[0][0] + front[-1][0]) / 2
        choices["equilibrada"] = min(front[1:-1], key=lambda point: abs(point[0] - midpoint))[1]
    if len(front) >= 2:
        choices["maxima"] = front[-1][1]

    elapsed = time.perf_counter() - start
    return {name: engine.describe_build(problem, build, "brute_force", elapsed)
            for name, build in choices.items()}, limited
