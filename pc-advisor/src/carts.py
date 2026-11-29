"""Carrinhos locais e validação de montagens com componentes fixados."""
from contextlib import closing
import math

import config
from src import db, engine, pareto

SCHEMA = """
CREATE TABLE IF NOT EXISTS build_cart (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    budget REAL NOT NULL,
    profile TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS build_cart_item (
    cart_id INTEGER NOT NULL REFERENCES build_cart(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    part_id TEXT NOT NULL,
    PRIMARY KEY (cart_id, category)
);
"""


def register(app, get_catalog, body_json, budget_from, profile_from, error, serialize):
    from flask import jsonify, request

    def connection():
        con = db.connect(app.config.get("CART_DB_PATH"))
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(SCHEMA)
        return con

    @app.get("/carts")
    def list_carts():
        with closing(connection()) as con:
            rows = con.execute("SELECT id, name, budget, profile FROM build_cart ORDER BY id")
            return jsonify({"carts": [dict(row) for row in rows]})

    @app.post("/carts")
    def create_cart():
        body = body_json()
        name = body.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise error("Informe um nome de 1 a 80 caracteres.")
        budget, profile = budget_from(body), profile_from(body)
        with closing(connection()) as con, con:
            cursor = con.execute("INSERT INTO build_cart(name, budget, profile) VALUES (?, ?, ?)",
                                 (name.strip(), budget, profile))
            return jsonify({"id": cursor.lastrowid}), 201

    @app.get("/carts/<int:cart_id>")
    @app.post("/carts/<int:cart_id>")
    def cart(cart_id):
        catalog = get_catalog()
        available = available_parts(catalog)
        with closing(connection()) as con, con:
            if request.method == "POST":
                con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM build_cart WHERE id = ?", (cart_id,)).fetchone()
            if row is None:
                raise error("Carrinho não encontrado.", 404)
            data = dict(row)
            action = None
            if request.method == "POST":
                body = body_json()
                action = body.get("action")
                if action in ("add", "remove"):
                    change_item(con, cart_id, action, body, available, error)
                elif action != "complete":
                    raise error("Ação inválida.")
            items = con.execute("SELECT category, part_id FROM build_cart_item WHERE cart_id = ?",
                                (cart_id,)).fetchall()

        data.update(describe(data["budget"], items, available))
        if action == "complete":
            data["result"] = complete(catalog, data, serialize)
        return jsonify(data)


def change_item(con, cart_id, action, body, available, error):
    category = body.get("category")
    if not isinstance(category, str) or category not in available:
        raise error("Categoria inválida.")
    if action == "remove":
        con.execute("DELETE FROM build_cart_item WHERE cart_id = ? AND category = ?",
                    (cart_id, category))
        return
    part_id = body.get("part_id")
    if not isinstance(part_id, str) or part_id not in available[category]:
        raise error("Peça indisponível nessa categoria.")
    con.execute("""INSERT INTO build_cart_item(cart_id, category, part_id) VALUES (?, ?, ?)
                   ON CONFLICT(cart_id, category) DO UPDATE SET part_id = excluded.part_id""",
                (cart_id, category, part_id))


def available_parts(catalog):
    return {category: {part["id"]: part for part in parts}
            for category, parts in catalog.parts.items()}


def read_cart(con, cart_id, available):
    rows = con.execute("""
        SELECT c.*, i.category, i.part_id
        FROM build_cart AS c LEFT JOIN build_cart_item AS i ON i.cart_id = c.id
        WHERE c.id = ?
    """, (cart_id,)).fetchall()
    if not rows:
        raise ValueError("Carrinho não encontrado.")
    cart = {key: rows[0][key] for key in ("id", "name", "budget", "profile")}
    return {**cart, **describe(cart["budget"], (row for row in rows if row["category"]), available)}


def save_build(con, catalog, cart, option):
    """Confere o estado do carrinho e salva a opção inteira em uma transação."""
    proposed = {part["category_id"]: part["id"] for part in option["pecas"]}
    available = available_parts(catalog)
    with con:
        con.execute("BEGIN IMMEDIATE")
        current = read_cart(con, cart["id"], available)
        if set(proposed) != set(engine.ORDER) or any(
            part_id not in available[category] for category, part_id in proposed.items()
        ):
            raise ValueError("A montagem contém peças indisponíveis. Gere novas opções.")
        if (current["budget"] != cart["budget"] or current["profile"] != cart["profile"]
                or current["selected"] not in (cart["selected"], proposed)):
            raise ValueError("O carrinho mudou desde a recomendação. Gere novas opções.")
        if any(proposed.get(category) != part_id
               for category, part_id in current["selected"].items()):
            raise ValueError("A montagem trocaria uma peça fixada. Gere novas opções.")
        build = {category: available[category][part_id] for category, part_id in proposed.items()}
        limit = min(current["budget"], option["orcamento_brl"])
        if engine.conflicts(build) or engine.build_cost(build) > limit + 1e-9:
            raise ValueError("A montagem ultrapassa o limite ou tem peças incompatíveis. Gere novas opções.")
        con.executemany("INSERT INTO build_cart_item(cart_id, category, part_id) VALUES (?, ?, ?)",
                        [(cart["id"], category, part_id) for category, part_id in proposed.items()
                         if category not in current["selected"]])


def describe(budget, items, available):
    selected = {item["category"]: item["part_id"] for item in items}
    fixed = {category: available[category][part_id] for category, part_id in selected.items()
             if part_id in available[category]}
    errors = [f"{config.CATEGORY_LABELS[cat]}: peça indisponível no catálogo ({part_id})."
              for cat, part_id in selected.items() if cat not in fixed]
    errors.extend(engine.conflicts(fixed))
    if "psu" in fixed and {"cpu", "gpu"}.intersection(fixed) and not {"cpu", "gpu"} <= fixed.keys():
        watts = (config.BASE_SYSTEM_W + sum(fixed[cat]["tdp_w"] for cat in ("cpu", "gpu")
                                          if cat in fixed)) * config.PSU_HEADROOM
        if fixed["psu"]["watts"] < watts:
            errors.append(f"Fonte insuficiente já com as peças marcadas. O mínimo estimado "
                          f"até aqui é {math.ceil(watts)} W.")
    subtotal = round(engine.build_cost(fixed), 2)
    remaining = round(budget - subtotal, 2)
    if remaining < 0:
        errors.append("O subtotal das peças fixadas ultrapassa o orçamento.")
    return {
        "selected": selected, "subtotal": subtotal, "remaining": remaining, "errors": errors,
        "pending": ["Confira os conectores da fonte e da GPU nas fichas dos modelos. "
                    "O catálogo atual não tem os campos necessários para essa verificação."],
        "options": {cat: [{"id": pid, "name": part["name"], "price": part["price_brl"]}
                          for pid, part in parts.items()] for cat, parts in available.items()},
    }


def complete(catalog, cart, serialize):
    if cart["errors"]:
        return {"erro": "Resolva os avisos de incompatibilidade ou orçamento para completar."}
    filtered = restrict_catalog(catalog, cart["selected"])
    result = engine.solve(filtered, cart["budget"], cart["profile"], method="greedy")
    return serialize(result)


def restrict_catalog(catalog, fixed):
    df = catalog.df
    for category, part_id in fixed.items():
        df = df[(df["category"] != category) | (df["id"] == part_id)]
    filtered = engine.Catalog(df)
    filtered.cpu_max, filtered.gpu_max = catalog.cpu_max, catalog.gpu_max
    return filtered


def compare_builds(catalog, cart, budget):
    if cart["errors"]:
        return {}, False, " ".join(cart["errors"])
    filtered = restrict_catalog(catalog, cart["selected"])
    cheapest = filtered.cheapest
    if cheapest is None:
        return {}, False, "Não há montagem compatível com todas as peças fixadas."
    minimum = engine.build_cost(cheapest)
    if minimum > budget + 1e-9:
        return {}, False, (f"O orçamento é insuficiente. A montagem compatível mais barata "
                           f"com as peças fixadas custa {engine.brl(minimum)}.")
    problem = engine.Problem(filtered, budget, cart["profile"])
    options, limited = pareto.options_with_budget(problem)
    if not options:
        return {}, limited, "A busca atingiu seu limite antes de encontrar uma montagem válida."
    return options, limited, None
