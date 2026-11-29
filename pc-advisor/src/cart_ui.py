"""Carrinhos do Streamlit, usando as mesmas tabelas e regras da interface PHP."""
from contextlib import closing

import streamlit as st

import config
from src import agent, carts, db
from src.profiles import PROFILES


def connection():
    con = db.connect()
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(carts.SCHEMA)
    return con


def list_carts():
    with closing(connection()) as con:
        return {row["id"]: dict(row) for row in con.execute("SELECT * FROM build_cart ORDER BY id")}


def add_part(cart_id, part):
    category, part_id = part["category_id"], part["id"]
    with closing(connection()) as con, con:
        carts.change_item(con, cart_id, "add", {"category": category, "part_id": part_id},
                          {category: {part_id: part}}, ValueError)


def render_carts(catalog):
    with st.form("new_cart"):
        name = st.text_input("Nome do carrinho", max_chars=80)
        budget = st.number_input("Orçamento em reais", min_value=1.0, max_value=1_000_000.0, value=6000.0)
        profile = st.selectbox("Uso principal", list(PROFILES), format_func=lambda p: PROFILES[p]["label"])
        if st.form_submit_button("Criar carrinho"):
            if name.strip():
                with closing(connection()) as con, con:
                    con.execute("INSERT INTO build_cart(name, budget, profile) VALUES (?, ?, ?)",
                                (name.strip(), budget, profile))
                st.rerun()
            st.warning("Informe o nome do carrinho.")
    entries = list_carts()
    if not entries:
        return
    cart_id = st.selectbox("Carrinho", list(entries),
                           format_func=lambda k: f"{entries[k]['name']} · #{k}")
    active = entries[cart_id]
    available = {cat: {p["id"]: p for p in parts} for cat, parts in catalog.parts.items()}
    with closing(connection()) as con:
        items = con.execute("SELECT category, part_id FROM build_cart_item WHERE cart_id = ?",
                            (cart_id,)).fetchall()
    active.update(carts.describe(active["budget"], items, available))
    st.caption(f"Subtotal {agent.brl(active['subtotal'])} · Restante {agent.brl(active['remaining'])}")
    for warning in active["errors"]:
        st.error(warning)
    for pending in active["pending"]:
        st.caption(pending)

    with st.form(f"parts_{cart_id}"):
        choices = {}
        for category, choices_by_id in available.items():
            current = active["selected"].get(category, "")
            options = ["", *choices_by_id]
            if current and current not in choices_by_id:
                options.append(current)
            choices[category] = st.selectbox(
                config.CATEGORY_LABELS[category], options, index=options.index(current),
                format_func=lambda key, sources=choices_by_id: (
                    sources[key]["name"] if key in sources else key or "Sem peça fixada"))
        if st.form_submit_button("Salvar peças fixadas"):
            with closing(connection()) as con, con:
                for category, part_id in choices.items():
                    if part_id == active["selected"].get(category, ""):
                        continue
                    carts.change_item(con, cart_id, "add" if part_id else "remove",
                                      {"category": category, "part_id": part_id}, available, ValueError)
            st.rerun()
    if st.button("Completar montagem", disabled=bool(active["errors"])):
        result = carts.complete(catalog, active, agent.result_to_dict)
        if "erro" in result:
            st.error(result["erro"])
        else:
            st.success(f"Montagem sugerida por {agent.brl(result['custo_total_brl'])}")
            st.dataframe([{"Categoria": p["categoria"], "Peça": p["nome"],
                           "Preço": agent.brl(p["preco_brl"])} for p in result["pecas"]],
                         hide_index=True)
