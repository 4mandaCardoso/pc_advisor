"""Motor de montagem: compatibilidade, custo, pontuação por perfil e algoritmos de busca.

O problema: escolher UMA peça de cada categoria (CPU, placa-mãe, RAM, GPU, gabinete, fonte,
SSD) de modo que (1) tudo seja compatível, (2) o custo caiba no orçamento e (3) a pontuação
para o perfil de uso seja máxima. É um problema de otimização com restrições.

Algoritmos implementados (comparados em src/evaluate.py):
  - brute_force : backtracking exaustivo com poda -> solução ÓTIMA (só para catálogos pequenos)
  - greedy      : parte da montagem mais barata e faz a troca com maior ganho por real gasto
  - hill_climb  : subida de encosta com reinícios aleatórios
  - genetic     : algoritmo genético
"""
import math
import random
import time
from dataclasses import dataclass, field

import config
from src.profiles import PROFILES, get_profile

ORDER = config.CATEGORIES                       # cpu, motherboard, ram, gpu, case, psu, ssd
REPAIR_ORDER = ["motherboard", "ram", "case", "psu"]


# ----------------------------------------------------------------------------------------
# Catálogo em memória
# ----------------------------------------------------------------------------------------
class Catalog:
    def __init__(self, df):
        d = df[df["price_brl"].notna() & (df["price_brl"] > 0)].copy()
        d = d[~(d["category"].isin(["cpu", "gpu"]) & d["perf"].isna())]
        self.df = d
        self.parts = {c: d[d["category"] == c].to_dict("records") for c in ORDER}
        empty = [c for c, v in self.parts.items() if not v]
        if empty:
            raise ValueError(f"Catálogo sem peças válidas (com preço) nas categorias: {empty}")
        self.cpu_max = max(p["perf"] for p in self.parts["cpu"])
        self.gpu_max = max(p["perf"] for p in self.parts["gpu"])
        self._cheapest = None

    @property
    def cheapest(self):
        """Montagem compatível de menor custo total (exata, por busca com poda)."""
        if self._cheapest is None:
            self._cheapest = _cheapest_build(self)
        return self._cheapest


# ----------------------------------------------------------------------------------------
# Regras de compatibilidade
# ----------------------------------------------------------------------------------------
def required_watts(build):
    return config.PSU_HEADROOM * (build["cpu"]["tdp_w"] + build["gpu"]["tdp_w"] + config.BASE_SYSTEM_W)


def _r_socket(b):
    c, m = b["cpu"], b["motherboard"]
    if c["socket"] != m["socket"]:
        return f"Soquete incompatível: CPU {c['socket']} x placa-mãe {m['socket']}."


def _r_ram(b):
    m, r = b["motherboard"], b["ram"]
    if m["ram_type"] != r["ram_type"]:
        return f"Memória incompatível: placa-mãe usa {m['ram_type'].upper()} e o kit é {r['ram_type'].upper()}."


def _r_gpu_len(b):
    g, c = b["gpu"], b["case"]
    if g["length_mm"] > c["max_gpu_mm"]:
        return f"A placa de vídeo ({g['length_mm']:.0f} mm) não cabe no gabinete (máx. {c['max_gpu_mm']:.0f} mm)."


def _r_form(b):
    m, c = b["motherboard"], b["case"]
    if config.FORM_RANK[m["form_factor"]] > config.FORM_RANK[c["max_form_factor"]]:
        return f"Placa-mãe {m['form_factor'].upper()} não cabe em gabinete {c['max_form_factor'].upper()}."


def _r_psu(b):
    need = required_watts(b)
    if b["psu"]["watts"] < need:
        return f"Fonte de {b['psu']['watts']:.0f} W é fraca: o sistema pede pelo menos {need:.0f} W."


RULES = [
    (("cpu", "motherboard"), _r_socket),
    (("motherboard", "ram"), _r_ram),
    (("gpu", "case"), _r_gpu_len),
    (("motherboard", "case"), _r_form),
    (("cpu", "gpu", "psu"), _r_psu),
]


def conflicts(build, cat=None, ignore=frozenset()):
    """Lista de mensagens de incompatibilidade. Se `cat` for dado, só regras que o envolvem.
    Regras que dependam de categorias em `ignore` são puladas. Funciona em montagens parciais."""
    msgs = []
    for cats, fn in RULES:
        if cat is not None and cat not in cats:
            continue
        if any(c in ignore for c in cats):
            continue
        if all(c in build for c in cats):
            m = fn(build)
            if m:
                msgs.append(m)
    return msgs


def compat_errors(build):
    return conflicts(build)


# ----------------------------------------------------------------------------------------
# Pontuação
# ----------------------------------------------------------------------------------------
def build_cost(build):
    return float(sum(p["price_brl"] for p in build.values()))


def _bound(p, key):
    """Limite inferior/superior do desempenho; se não houver, usa o valor central."""
    v = p.get(key)
    return p["perf"] if v is None or v != v else v


def components(build, catalog, profile, cpu_perf=None, gpu_perf=None):
    t = profile["targets"]
    cpu_perf = build["cpu"]["perf"] if cpu_perf is None else cpu_perf
    gpu_perf = build["gpu"]["perf"] if gpu_perf is None else gpu_perf
    return {
        "cpu": cpu_perf / catalog.cpu_max,
        "gpu": gpu_perf / catalog.gpu_max,
        "vram": min(build["gpu"]["vram_gb"] / t["vram_gb"], 1.0),
        "ram": min(build["ram"]["capacity_gb"] / t["ram_gb"], 1.0),
        "ssd": min(build["ssd"]["capacity_gb"] / t["ssd_gb"], 1.0),
    }


def score_build(build, catalog, profile, weights=None, cpu_perf=None, gpu_perf=None):
    """Nota 0-100 do perfil. Retorna (nota, componentes, equilíbrio CPU/GPU)."""
    comp = components(build, catalog, profile, cpu_perf, gpu_perf)
    w = weights or profile["weights"]
    raw = sum(w[k] * comp[k] for k in comp)
    hi, lo = max(comp["cpu"], comp["gpu"]), min(comp["cpu"], comp["gpu"])
    balance = lo / hi if hi > 0 else 1.0
    factor = 1.0 - profile["balance_alpha"] * (1.0 - balance)
    return 100.0 * raw * factor, comp, balance


def score_interval(build, catalog, profile, weights=None):
    """Faixa provável da nota: varre os 4 cenários (CPU e GPU no limite inferior/superior do
    intervalo de predição do modelo) e devolve (mínimo, máximo)."""
    scores = []
    for c in ("perf_lo", "perf_hi"):
        for g in ("perf_lo", "perf_hi"):
            scores.append(score_build(build, catalog, profile, weights,
                                      _bound(build["cpu"], c), _bound(build["gpu"], g))[0])
    return min(scores), max(scores)


def brl(x):
    """Formata em reais no padrão brasileiro: 3450 -> 'R$ 3.450,00'."""
    return "R$ " + f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tier(score):
    if score < 25:
        return "entrada"
    if score < 50:
        return "intermediário"
    if score < 75:
        return "alto desempenho"
    return "topo de linha"


@dataclass
class Problem:
    catalog: Catalog
    budget: float
    profile_name: str
    weights: dict = None
    price_sensitivity: float = 0.0   # 0 = usa o orçamento à vontade; 1 = quer gastar o mínimo
    risk_aversion: float = 0.0       # 0 = confia na nota central; 1 = otimiza o pior cenário

    def __post_init__(self):
        self.profile = get_profile(self.profile_name)

    def cost(self, b):
        return build_cost(b)

    def score(self, b):
        s = score_build(b, self.catalog, self.profile, self.weights)[0]
        if self.risk_aversion > 0:
            lo = score_interval(b, self.catalog, self.profile, self.weights)[0]
            s = (1.0 - self.risk_aversion) * s + self.risk_aversion * lo
        return s

    def objective(self, b):
        """Nota menos uma penalidade proporcional ao quanto do orçamento foi gasto.
        O termo 0.01 é só um desempate: entre montagens de mesma nota, vale a mais barata."""
        return self.score(b) - (20.0 * self.price_sensitivity + 0.01) * (self.cost(b) / self.budget)

    def feasible(self, b):
        return (all(c in b for c in ORDER) and not conflicts(b)
                and self.cost(b) <= self.budget + 1e-9)


# ----------------------------------------------------------------------------------------
# Busca exaustiva (ótima)
# ----------------------------------------------------------------------------------------
class SearchLimit(Exception):
    pass


def _suffix_min_costs(catalog):
    mins = [min(p["price_brl"] for p in catalog.parts[c]) for c in ORDER]
    return [sum(mins[i:]) for i in range(len(ORDER) + 1)]


def enumerate_builds(problem, max_nodes=3_000_000):
    """Gera todas as montagens compatíveis dentro do orçamento (backtracking com poda)."""
    suffix = _suffix_min_costs(problem.catalog)
    nodes = 0
    build = {}

    def rec(i, cost):
        nonlocal nodes
        if i == len(ORDER):
            yield dict(build)
            return
        cat = ORDER[i]
        for p in problem.catalog.parts[cat]:
            nodes += 1
            if nodes > max_nodes:
                raise SearchLimit()
            c = cost + p["price_brl"]
            if c + suffix[i + 1] > problem.budget + 1e-9:
                continue
            build[cat] = p
            if not conflicts(build, cat):
                yield from rec(i + 1, c)
            del build[cat]

    yield from rec(0, 0.0)


def brute_force(problem, rng=None, max_nodes=3_000_000):
    best, best_obj = None, -math.inf
    try:
        for b in enumerate_builds(problem, max_nodes):
            o = problem.objective(b)
            if o > best_obj + 1e-12 or (abs(o - best_obj) <= 1e-12 and best
                                        and problem.cost(b) < problem.cost(best)):
                best, best_obj = b, o
    except SearchLimit:
        pass  # devolve o melhor encontrado até aqui
    return best


def _cheapest_build(catalog):
    suffix = _suffix_min_costs(catalog)
    best = {"cost": math.inf, "build": None}
    build = {}

    def rec(i, cost):
        if i == len(ORDER):
            if cost < best["cost"]:
                best["cost"], best["build"] = cost, dict(build)
            return
        cat = ORDER[i]
        for p in sorted(catalog.parts[cat], key=lambda x: x["price_brl"]):
            c = cost + p["price_brl"]
            if c + suffix[i + 1] >= best["cost"]:
                continue
            build[cat] = p
            if not conflicts(build, cat):
                rec(i + 1, c)
            del build[cat]

    rec(0, 0.0)
    return best["build"]


# ----------------------------------------------------------------------------------------
# Reparo e vizinhança (usados por greedy, hill climbing e GA)
# ----------------------------------------------------------------------------------------
def repair(build, catalog, fixed=None):
    """Troca por peças compatíveis (as mais baratas) o que ficou em conflito, preservando a
    categoria `fixed` (a que acabou de ser trocada). Retorna None se não houver conserto."""
    b = dict(build)
    for i, cat in enumerate(REPAIR_ORDER):
        if cat == fixed:
            continue
        ignore = frozenset(REPAIR_ORDER[i + 1:]) - ({fixed} if fixed else set())
        if not conflicts(b, cat, ignore):
            continue
        for o in sorted(catalog.parts[cat], key=lambda x: x["price_brl"]):
            t = dict(b)
            t[cat] = o
            if not conflicts(t, cat, ignore):
                b = t
                break
        else:
            return None
    return b if not conflicts(b) else None


def neighbors(build, catalog):
    for cat in ORDER:
        for p in catalog.parts[cat]:
            if p["id"] == build[cat]["id"]:
                continue
            t = dict(build)
            t[cat] = p
            r = repair(t, catalog, fixed=cat)
            if r is not None:
                yield r


def random_feasible(problem, rng, tries=300):
    cat = problem.catalog
    for _ in range(tries):
        b = {c: rng.choice(cat.parts[c]) for c in ORDER}
        r = repair(b, cat)
        if r is not None and problem.cost(r) <= problem.budget:
            return r
    c = cat.cheapest
    return c if c is not None and problem.cost(c) <= problem.budget else None


# ----------------------------------------------------------------------------------------
# Algoritmos heurísticos
# ----------------------------------------------------------------------------------------
def greedy(problem, rng=None):
    cur = problem.catalog.cheapest
    if cur is None or problem.cost(cur) > problem.budget:
        return None
    while True:
        cur_obj, cur_cost = problem.objective(cur), problem.cost(cur)
        best, best_ratio = None, 0.0
        for n in neighbors(cur, problem.catalog):
            cost = problem.cost(n)
            if cost > problem.budget + 1e-9:
                continue
            gain = problem.objective(n) - cur_obj
            if gain <= 1e-9:
                continue
            dc = cost - cur_cost
            ratio = math.inf if dc <= 0 else gain / dc
            if ratio > best_ratio:
                best, best_ratio = n, ratio
        if best is None:
            return cur
        cur = best


def hill_climb(problem, rng, restarts=8):
    starts = [problem.catalog.cheapest] + [random_feasible(problem, rng) for _ in range(restarts)]
    best, best_obj = None, -math.inf
    for s in starts:
        if s is None or problem.cost(s) > problem.budget:
            continue
        cur, cur_obj = s, problem.objective(s)
        while True:
            nxt, nxt_obj = None, cur_obj
            for n in neighbors(cur, problem.catalog):
                if problem.cost(n) > problem.budget + 1e-9:
                    continue
                o = problem.objective(n)
                if o > nxt_obj + 1e-9:
                    nxt, nxt_obj = n, o
            if nxt is None:
                break
            cur, cur_obj = nxt, nxt_obj
        if cur_obj > best_obj:
            best, best_obj = cur, cur_obj
    return best


def genetic(problem, rng, pop_size=60, generations=60, mut_rate=0.2, elite=2):
    cat = problem.catalog

    def fitness(b):
        r = repair(b, cat)
        if r is None:
            return -1e6, None
        over = problem.cost(r) - problem.budget
        if over > 1e-9:
            return -1e3 - over, r
        return problem.objective(r), r

    pop = []
    for _ in range(pop_size):
        b = random_feasible(problem, rng)
        if b is None:
            return None
        pop.append(b)
    pop[0] = cat.cheapest if problem.cost(cat.cheapest) <= problem.budget else pop[0]

    def tournament(scored):
        return max(rng.sample(scored, 3), key=lambda x: x[0])[1]

    best, best_fit = None, -math.inf
    for _ in range(generations):
        scored = []
        for b in pop:
            f, r = fitness(b)
            scored.append((f, r if r is not None else b))
            if r is not None and f > best_fit:
                best, best_fit = r, f
        scored.sort(key=lambda x: -x[0])
        nxt = [s[1] for s in scored[:elite]]
        while len(nxt) < pop_size:
            p1, p2 = tournament(scored), tournament(scored)
            child = {c: (p1[c] if rng.random() < 0.5 else p2[c]) for c in ORDER}
            for c in ORDER:
                if rng.random() < mut_rate:
                    child[c] = rng.choice(cat.parts[c])
            nxt.append(child)
        pop = nxt
    if best is None or problem.cost(best) > problem.budget + 1e-9:
        return None
    return best


METHODS = {"brute_force": brute_force, "greedy": greedy, "hill_climb": hill_climb,
           "genetic": genetic}


# ----------------------------------------------------------------------------------------
# Interface de alto nível
# ----------------------------------------------------------------------------------------
@dataclass
class Result:
    ok: bool
    message: str = ""
    method: str = ""
    seconds: float = 0.0
    build: dict = field(default_factory=dict)
    cost: float = 0.0
    budget: float = 0.0
    profile: str = ""
    score: float = 0.0
    objective: float = 0.0
    components: dict = field(default_factory=dict)
    balance: float = 1.0
    scores_by_profile: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    min_cost: float = 0.0
    score_range: tuple = (0.0, 0.0)


def _price_warnings(build):
    w = []
    sources = {p.get("price_source", "") for p in build.values()}
    if "exemplo" in sources:
        w.append("Alguns preços são de EXEMPLO (fictícios). Atualize os preços antes de confiar no custo.")
    dates = [p["price_date"] for p in build.values() if p.get("price_date")]
    if dates:
        w.append(f"Preço mais antigo da montagem coletado em {min(dates)[:10]}; preços mudam o tempo todo.")
    prev = [p["name"] for p in build.values() if p.get("perf_source") == "previsto"]
    if prev:
        w.append("Desempenho PREVISTO pelo modelo (não medido) para: " + ", ".join(prev)
                 + ". A faixa da nota reflete essa incerteza.")
    for p in build.values():
        if p.get("notes"):
            w.append(f"{p['name']}: {p['notes']}")
    return w


def solve(catalog, budget, profile_name="gaming", method="genetic", weights=None,
          price_sensitivity=0.0, seed=0, risk_aversion=0.0):
    get_profile(profile_name)
    if method not in METHODS:
        raise ValueError(f"Método desconhecido: {method}. Opções: {list(METHODS)}")
    cheapest = catalog.cheapest
    if cheapest is None:
        return Result(False, "Não há montagem compatível possível com este catálogo.")
    min_cost = build_cost(cheapest)
    if budget < min_cost:
        return Result(False, f"Orçamento insuficiente: a montagem completa compatível mais barata "
                             f"do catálogo custa {brl(min_cost)}.", budget=budget,
                      profile=profile_name, min_cost=min_cost)
    problem = Problem(catalog, float(budget), profile_name, weights, price_sensitivity,
                      risk_aversion)
    rng = random.Random(seed)
    t0 = time.perf_counter()
    build = METHODS[method](problem, rng)
    secs = time.perf_counter() - t0
    if build is None or not problem.feasible(build):
        return Result(False, "Não consegui montar uma configuração válida neste orçamento.",
                      method=method, seconds=secs, budget=budget, profile=profile_name)
    return describe_build(problem, build, method, secs)


def describe_build(problem, build, method, secs):
    catalog, weights = problem.catalog, problem.weights
    sc, comp, bal = score_build(build, catalog, problem.profile, weights)
    by_profile = {n: round(score_build(build, catalog, PROFILES[n])[0], 1) for n in PROFILES}
    rng_ = score_interval(build, catalog, problem.profile, weights)
    return Result(True, "ok", method, secs, build, problem.cost(build), problem.budget,
                  problem.profile_name, sc, problem.objective(build), comp, bal, by_profile,
                  _price_warnings(build), score_range=rng_)
