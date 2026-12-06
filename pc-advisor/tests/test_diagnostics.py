import pytest
from streamlit.testing.v1 import AppTest

import config
from src import agent, catalog as catalog_mod
from tests.helpers import make_catalog


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "advisor.sqlite")
    monkeypatch.delenv("PC_ADVISOR_OLLAMA_MODEL", raising=False)
    return make_catalog()


def test_streamlit_investigates_and_remembers_memory_change(catalog, monkeypatch):
    monkeypatch.setattr(catalog_mod, "load_catalog", lambda: catalog.df)
    app = AppTest.from_file(str(config.ROOT / "app.py"), default_timeout=30).run()
    conversation = [
        ("Meu PC não liga", "alguma ventoinha gira"),
        ("As ventoinhas giram", "recebe energia"),
        ("Mas a tela fica preta", "falta de vídeo ou falha no autoteste"),
        ("Coloquei outro pente", "inscrição"),
        ("A luz DRAM fica acesa", "Como você mexeu na RAM"),
    ]
    for index, (prompt, expected) in enumerate(conversation):
        app.chat_input[0].set_value(prompt).run()
        assert not app.exception
        turn = app.session_state["advisor_turns"][index]
        assert expected in turn["text"]
        assert turn["actions"] == []

    app.button(key="advisor_reset").click().run()
    app.chat_input[0].set_value("A luz DRAM fica acesa").run()
    answer = app.session_state["advisor_turns"][0]["text"]
    assert "DRAM" in answer
    assert "Como você mexeu na RAM" not in answer


def test_diagnosis_distinguishes_no_power_from_no_boot(catalog):
    advisor = agent.Agent(catalog, method="greedy")
    assert "alguma luz" in advisor.chat("Meu PC não liga")
    assert "alimentação" in advisor.chat("Não acende nenhuma luz e a ventoinha não gira")
    assert "recebe energia" in advisor.chat("Agora acende uma luz")
    assert "onde ela para" in advisor.chat("Travou no logo da fabricante")
    assert "SSD ou HD" in advisor.chat("A mensagem é No bootable device")


def test_notebook_reply_uses_previously_reported_device(catalog):
    advisor = agent.Agent(catalog, method="greedy")
    assert "alguma luz" in advisor.chat("Meu notebook não liga")
    assert "carregador" in advisor.chat("Nada")
    answer = advisor.chat("Agora acende uma luz, mas a tela está preta")
    assert "logotipo por um instante" in answer
    assert "monitor está ligado" not in answer


def test_diagnosis_routes_still_allow_normal_build_requests(catalog):
    advisor = agent.Agent(catalog, method="greedy")
    assert "alguma luz" in advisor.chat("Meu PC não liga")
    assert "orçamento" in advisor.chat("Monte um PC para jogar")
    advisor.chat("6 mil")
    assert advisor.tool_log[0][0] == "montar_pc"
    assert advisor.diagnosis is None
