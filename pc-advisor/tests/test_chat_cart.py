from contextlib import closing

import pytest
from streamlit.testing.v1 import AppTest

import config
from src import agent, cart_ui, carts, catalog as catalog_mod, engine
from tests.helpers import make_catalog


@pytest.fixture
def saved_cart(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "advisor.sqlite")
    catalog = make_catalog()
    gpu = catalog.cheapest["gpu"]["id"]
    with closing(cart_ui.connection()) as con, con:
        cart_id = con.execute(
            "INSERT INTO build_cart(name, budget, profile) VALUES ('Meu PC', 6000, 'gaming')"
        ).lastrowid
        con.execute("INSERT INTO build_cart_item VALUES (?, 'gpu', ?)", (cart_id, gpu))
    return catalog, cart_id, gpu


def test_streamlit_compares_and_saves_active_cart(saved_cart, monkeypatch):
    catalog, cart_id, gpu = saved_cart
    monkeypatch.setattr(catalog_mod, "load_catalog", lambda: catalog.df)
    with closing(cart_ui.connection()) as con, con:
        another_id = con.execute(
            "INSERT INTO build_cart(name, budget, profile) VALUES ('Outro PC', 5000, 'video')"
        ).lastrowid
    app = AppTest.from_file(str(config.ROOT / "app.py"), default_timeout=20).run()
    app.selectbox(key="advisor_cart_selector").select(cart_id).run()
    app.chat_input[0].set_value("O que falta nessa montagem do carrinho?").run()
    assert any("Processador" in block.value and "Faltam:" in block.value for block in app.markdown)

    app.chat_input[0].set_value("Monte um PC para jogos de até R$ 5.000").run()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["Econômica", "Maior desempenho"]
    comparison = app.session_state["advisor_turns"][-1]["actions"][0][1]
    assert comparison["cart"]["id"] == cart_id
    build_ids = set()
    available = carts.available_parts(catalog)
    for option in comparison["opcoes"].values():
        selected = {part["category_id"]: part["id"] for part in option["pecas"]}
        assert selected["gpu"] == gpu
        assert option["custo_total_brl"] <= 5000
        assert not engine.conflicts({c: available[c][p] for c, p in selected.items()})
        build_ids.add(tuple(selected[c] for c in engine.ORDER))
    assert len(build_ids) == 2

    app.selectbox(key="advisor_cart_selector").select(another_id).run()
    app.button(key="save_build_1_maxima").click().run()
    assert not app.exception
    assert "Maior desempenho salva" in app.success[0].value
    app.sidebar.radio[0].set_value("Carrinhos").run()
    assert not app.exception
    expected = {p["category_id"]: p["id"] for p in comparison["opcoes"]["maxima"]["pecas"]}
    assert cart_ui.get_cart(catalog, cart_id)["selected"] == expected
    assert cart_ui.get_cart(catalog, another_id)["selected"] == {}


def test_exact_budget_and_conflicting_parts(saved_cart):
    catalog, cart_id, _ = saved_cart
    cart = cart_ui.get_cart(catalog, cart_id)
    minimum = engine.build_cost(catalog.cheapest)
    assistant = agent.Agent(catalog)

    reply = assistant.chat(f"Compare montagens do carrinho até {agent.brl(minimum - 1)}", cart)
    assert "insuficiente" in reply
    assert not assistant.tool_log

    assistant.chat(f"Compare montagens do carrinho até {agent.brl(minimum)}", cart)
    assert list(assistant.tool_log[0][2]["opcoes"]) == ["economica"]

    cpu = catalog.cheapest["cpu"]
    board = next(p for p in catalog.parts["motherboard"] if p["socket"] != cpu["socket"])
    with closing(cart_ui.connection()) as con, con:
        con.executemany("INSERT INTO build_cart_item VALUES (?, ?, ?)",
                        [(cart_id, "cpu", cpu["id"]), (cart_id, "motherboard", board["id"])])
    reply = assistant.chat(agent.CART_PROMPT, cart_ui.get_cart(catalog, cart_id))
    assert "Soquete incompatível" in reply
    assert not assistant.tool_log


def test_saving_stale_option_keeps_newly_fixed_part(saved_cart):
    catalog, cart_id, gpu = saved_cart
    cart = cart_ui.get_cart(catalog, cart_id)
    assistant = agent.Agent(catalog)
    assistant.chat(agent.CART_PROMPT, cart)
    option = assistant.tool_log[0][2]["opcoes"]["economica"]
    replacement = next(p["id"] for p in catalog.parts["gpu"] if p["id"] != gpu)
    cart_ui.add_part(cart_id, {"category_id": "gpu", "id": replacement})

    with pytest.raises(ValueError, match="O carrinho mudou"):
        cart_ui.save_build(catalog, cart, option)
    assert cart_ui.get_cart(catalog, cart_id)["selected"] == {"gpu": replacement}
