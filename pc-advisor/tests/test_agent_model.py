import numpy as np
import pandas as pd

from src import agent, perf_model
from src.prepare_training import parse_rename, to_number
from tests.helpers import make_catalog

CAT = make_catalog()


def test_toolbox_monta_e_aprende_com_feedback():
    tb = agent.ToolBox(CAT, method="brute_force")
    a = tb.run("montar_pc", {"orcamento_brl": 6000, "perfil": "gaming"})
    assert a["custo_total_brl"] <= 6000 and len(a["pecas"]) == 7
    peso_antes = a["preferencias_aprendidas"]["pesos"]["gpu"]
    b = tb.run("dar_feedback", {"tipo": "mais_gpu"})
    assert b["preferencias_aprendidas"]["pesos"]["gpu"] > peso_antes


def test_toolbox_erros_sao_devolvidos_sem_quebrar():
    tb = agent.ToolBox(CAT)
    assert "erro" in tb.run("dar_feedback", {"tipo": "mais_gpu"})
    assert "erro" in tb.run("montar_pc", {"orcamento_brl": 500, "perfil": "gaming"})
    assert "erro" in tb.run("ferramenta_inexistente", {})
    assert "erro" in tb.run("montar_pc", {"orcamento_brl": 5000})   # argumento faltando


def test_buscar_pecas_ordena_e_filtra():
    tb = agent.ToolBox(CAT)
    r = tb.run("buscar_pecas", {"categoria": "gpu", "preco_max_brl": 3000, "ordenar_por": "preco"})
    precos = [p["preco_brl"] for p in r["pecas"]]
    assert precos == sorted(precos) and max(precos) <= 3000


def test_agente_local_pergunta_orcamento_e_monta():
    ag = agent.Agent(CAT, method="greedy")
    assert "orçamento" in ag.chat("Monte um PC para jogar")
    reply = ag.chat("6 mil")
    name, args, out = ag.tool_log[0]
    assert name == "montar_pc"
    assert args["orcamento_brl"] == 6000 and args["perfil"] == "gaming"
    assert agent.brl(out["custo_total_brl"]) in reply
    assert "faixa estimada" in reply


def test_agente_local_busca_ajusta_e_compara():
    ag = agent.Agent(CAT, method="greedy")
    ag.chat("Liste GPUs até R$ 2.000,50")
    assert ag.tool_log[0][1]["preco_max_brl"] == 2000.50
    ag.chat("Monte um PC para jogar até 6k")
    ag.chat("Compare opções para programar")
    assert ag.tool_log[0][0] == "comparar_opcoes"
    ag.chat("Quero mais RAM")
    assert ag.tool_log[0][2]["preferencias_aprendidas"]["perfil"] == "gaming"


def test_extracao_de_orcamento_e_ambiguidades():
    from src.nlu import amounts, normalize

    assert amounts(normalize("até r$ 6.000,50 com 32 gb")) == [6000.50]
    assert amounts(normalize("até -5000")) == [-5000]
    assert amounts("r$ -5000") == [-5000]
    assert amounts("quero rtx 4060 com 16 gb") == []
    ag = agent.Agent(CAT, method="greedy")
    assert "priorizar" in ag.chat("Monte um PC para jogar e editar vídeo até 6 mil")
    ag.chat("jogos")
    assert ag.tool_log[0][1]["orcamento_brl"] == 6000


def test_to_number_e_parse_rename():
    s = pd.Series(["8 GB", "2,460 MHz", "115 W", "sem numero"])
    assert to_number(s).iloc[:3].tolist() == [8.0, 2460.0, 115.0]
    assert np.isnan(to_number(s).iloc[3])
    assert parse_rename("a=b, c=d") == {"a": "b", "c": "d"}


def test_treino_aprende_relacao_simples_e_bate_o_baseline():
    rng = np.random.default_rng(0)
    n = 300
    df = pd.DataFrame({"cores": rng.integers(2, 25, n), "threads": rng.integers(4, 49, n),
                       "base_clock_ghz": rng.uniform(2, 4.5, n), "boost_clock_ghz": rng.uniform(3, 5.5, n),
                       "l3_mb": rng.uniform(8, 96, n), "tdp_w": rng.uniform(35, 250, n),
                       "vendor": rng.choice(["amd", "intel"], n)})
    df["bench_score"] = df["cores"] ** 0.8 * df["boost_clock_ghz"] * 1000 * rng.lognormal(0, 0.05, n)
    m = perf_model.train("cpu", df=df, save=False, verbose=False)
    assert m["test"]["r2"] > 0.85
    assert m["test"]["mae"] < m["test_baseline"]["mae"] / 2

