import random

from src import engine
from src.evaluate import independent_check
from tests.helpers import make_catalog

CAT = make_catalog()


def _part(cat, pid):
    return next(p for p in CAT.parts[cat] if p["id"] == pid)


def test_socket_incompativel_e_detectado():
    b = {"cpu": _part("cpu", "cpu_r5_5600"), "motherboard": _part("motherboard", "mb_b650m")}
    assert any("Soquete" in m for m in engine.compat_errors(b))


def test_ram_ddr_incompativel():
    b = {"motherboard": _part("motherboard", "mb_b650m"), "ram": _part("ram", "ram_16_ddr4")}
    assert any("Memória" in m for m in engine.compat_errors(b))


def test_gpu_grande_nao_cabe_em_gabinete_pequeno():
    b = {"gpu": _part("gpu", "gpu_rtx4070tis"), "case": _part("case", "case_matx")}
    assert any("não cabe" in m for m in engine.compat_errors(b))


def test_fonte_fraca_e_detectada():
    b = {"cpu": _part("cpu", "cpu_i7_13700k"), "gpu": _part("gpu", "gpu_rtx4070tis"),
         "psu": _part("psu", "psu_550")}
    assert any("fraca" in m for m in engine.compat_errors(b))


def test_montagem_compativel_passa():
    b = {"cpu": _part("cpu", "cpu_r5_5600"), "motherboard": _part("motherboard", "mb_b550m"),
         "ram": _part("ram", "ram_16_ddr4"), "gpu": _part("gpu", "gpu_rtx4060"),
         "case": _part("case", "case_matx"), "psu": _part("psu", "psu_550"),
         "ssd": _part("ssd", "ssd_500")}
    assert engine.compat_errors(b) == []


def test_montagem_mais_barata_e_compativel():
    assert engine.compat_errors(CAT.cheapest) == []
    assert engine.build_cost(CAT.cheapest) == 3450.0


def test_orcamento_insuficiente_retorna_erro_claro():
    r = engine.solve(CAT, 1000, "gaming", "greedy")
    assert not r.ok and "insuficiente" in r.message and r.min_cost == 3450.0


def test_todos_os_metodos_respeitam_orcamento_e_compatibilidade():
    for method in engine.METHODS:
        for profile in ("gaming", "video", "programacao", "ia_local"):
            for budget in (3500, 5000, 8000, 15000):
                r = engine.solve(CAT, budget, profile, method, seed=3)
                assert r.ok, (method, profile, budget, r.message)
                assert independent_check(r.build, budget) == [], (method, profile, budget)


def test_forca_bruta_e_otima_e_heuristicas_nao_a_superam():
    for profile in ("gaming", "video"):
        for budget in (4000, 6000, 10000):
            prob = engine.Problem(CAT, budget, profile)
            opt = prob.objective(engine.brute_force(prob))
            for m in ("greedy", "hill_climb", "genetic"):
                b = engine.METHODS[m](prob, random.Random(0))
                assert prob.objective(b) <= opt + 1e-9


def test_mais_orcamento_nunca_piora_a_nota_otima():
    prev = -1
    for budget in (3500, 4500, 6000, 9000, 15000):
        r = engine.solve(CAT, budget, "gaming", "brute_force")
        assert r.score >= prev - 1e-9
        prev = r.score


def test_perfil_gaming_prefere_gpu_mais_forte_que_programacao():
    g = engine.solve(CAT, 6000, "gaming", "brute_force")
    p = engine.solve(CAT, 6000, "programacao", "brute_force")
    assert g.build["gpu"]["perf"] >= p.build["gpu"]["perf"]


def test_reparo_troca_placa_mae_quando_cpu_muda_de_soquete():
    base = dict(CAT.cheapest)                         # AM4
    base["cpu"] = _part("cpu", "cpu_r5_7600")         # AM5 -> placa-mãe precisa mudar
    fixed = engine.repair(base, CAT, fixed="cpu")
    assert fixed is not None and engine.compat_errors(fixed) == []
    assert fixed["motherboard"]["socket"] == "AM5"


def test_brl_formatacao():
    assert engine.brl(3450) == "R$ 3.450,00"
