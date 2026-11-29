import os
import tempfile

import pytest  # noqa: F401  (só para o pytest reconhecer o arquivo)

from src import db, prices
from src.preferences import UserPrefs


def test_feedback_aumenta_peso_e_soma_continua_1():
    p = UserPrefs("gaming")
    antes = p.weights["ram"]
    p.update("mais_ram")
    assert p.weights["ram"] > antes
    assert abs(sum(p.weights.values()) - 1.0) < 1e-9


def test_feedback_preco_ajusta_sensibilidade_com_limites():
    p = UserPrefs("gaming")
    for _ in range(10):
        p.update("mais_barato")
    assert p.price_sensitivity == 1.0
    for _ in range(10):
        p.update("mais_potente")
    assert p.price_sensitivity == 0.0


def test_feedback_invalido_gera_erro():
    with pytest.raises(ValueError):
        UserPrefs("gaming").update("xyz")


def _it(title, price, cond="new", cur="BRL"):
    return {"title": title, "price": price, "condition": cond, "currency_id": cur,
            "permalink": "http://x/" + title}


def test_estimate_price_filtra_usados_acessorios_e_outliers():
    res = [_it("Processador AMD Ryzen 5 5600 AM4", 600), _it("Ryzen 5 5600 Box", 620),
           _it("Ryzen 5 5600 novo lacrado", 640), _it("Ryzen 5 5600 usado", 300),
           _it("Ryzen 5 5600X", 800), _it("Suporte para Ryzen 5 5600", 20),
           _it("Ryzen 5 5600 golpe", 50), _it("Ryzen 5 5600 importado", 700, cur="USD"),
           _it("Ryzen 5 5600 reembalado", 500, cond="used")]
    est = prices.estimate_price(res, ["ryzen", "5600"], "5600x|5600g")
    assert est is not None
    price, url, n = est
    assert 600 <= price <= 640 and n == 3


def test_estimate_price_poucos_anuncios_retorna_none():
    assert prices.estimate_price([_it("Ryzen 5 5600", 600)], ["5600"]) is None


class FakeResp:
    def __init__(self, data):
        self._d = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, **kw):
        self.calls.append(("post", url))
        return FakeResp({"access_token": "TOKEN123"})

    def get(self, url, **kw):
        self.calls.append(("get", url, kw.get("headers", {}).get("Authorization")))
        return FakeResp({"results": [_it("Ryzen 5 5600 a", 600), _it("Ryzen 5 5600 b", 610),
                                     _it("Ryzen 5 5600 c", 620)]})


def test_cliente_autentica_busca_e_grava_historico_no_banco():
    import pandas as pd
    sess = FakeSession()
    client = prices.MercadoLivreClient("id", "secret", session=sess, sleep=0)
    specs = pd.DataFrame([{"id": "cpu_r5_5600", "search_query": "ryzen 5 5600",
                           "must_include": "ryzen|5600", "exclude_regex": ""}])
    with tempfile.TemporaryDirectory() as d:
        con = db.connect(os.path.join(d, "t.db"))
        rep = prices.update_prices_from_api(specs, client, con, verbose=False)
        assert rep["atualizadas"] == [("cpu_r5_5600", 610.0)] and not rep["falharam"]
        assert ("get", "https://api.mercadolibre.com/sites/MLB/search", "Bearer TOKEN123") in sess.calls
        assert db.latest_prices(con)["cpu_r5_5600"]["price"] == 610.0
        assert len(db.price_history(con, "cpu_r5_5600")) == 1
        con.close()


def test_banco_guarda_historico_e_devolve_o_mais_recente():
    with tempfile.TemporaryDirectory() as d:
        con = db.connect(os.path.join(d, "t.db"))
        db.save_price(con, "x", 100, "manual", when="2026-01-01T00:00:00")
        db.save_price(con, "x", 90, "manual", when="2026-02-01T00:00:00")
        assert db.latest_prices(con)["x"]["price"] == 90
        assert [r["price_brl"] for r in db.price_history(con, "x")] == [100.0, 90.0]
        con.close()
