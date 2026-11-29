import json

from src import agent
from src.api import create_app
from tests.helpers import make_catalog

CAT = make_catalog()


def client(**kw):
    return create_app(catalog=CAT, **kw).test_client()


def post(c, path, data, **kw):
    return c.post(path, data=json.dumps(data), content_type="application/json", **kw)


def test_health_e_meta():
    c = client()
    assert c.get("/health").get_json() == {"ok": True}
    m = c.get("/meta").get_json()
    assert m["ok"] and "gaming" in m["perfis"] and m["custo_minimo_brl"] == 3450.0
    assert m["chat_ativo"] is True and m["precos_de_exemplo"] is True


def test_build_valido_devolve_montagem_completa():
    r = post(client(), "/build", {"budget": 6000, "profile": "gaming", "method": "greedy"})
    d = r.get_json()
    assert r.status_code == 200 and d["ok"] and len(d["pecas"]) == 7
    assert d["custo_total_brl"] <= 6000 and "componentes" in d and "tempo_ms" in d


def test_build_orcamento_baixo_e_erro_de_negocio_nao_http():
    r = post(client(), "/build", {"budget": 1000, "profile": "gaming"})
    d = r.get_json()
    assert r.status_code == 200 and d["ok"] is False and d["custo_minimo_brl"] == 3450.0


def test_build_valida_entradas():
    c = client()
    for bad in ({"budget": -5, "profile": "gaming"}, {"budget": "abc", "profile": "gaming"},
                {"budget": 6000, "profile": "xyz"}, {"budget": 6000, "profile": "gaming", "method": "x"},
                {"budget": True, "profile": "gaming"}, {"budget": 1e12, "profile": "gaming"},
                {"budget": float("nan"), "profile": "gaming"}):
        r = post(c, "/build", bad)
        assert r.status_code == 400 and r.get_json()["ok"] is False, bad
    assert c.post("/build", data="não é json", content_type="application/json").status_code == 400


def test_corpo_grande_e_rejeitado():
    r = client().post("/build", data="x" * 40000, content_type="application/json")
    assert r.status_code == 413 and r.get_json()["ok"] is False


def test_token_obrigatorio_quando_configurado():
    c = client(token="segredo")
    assert c.get("/health").status_code == 200                   # health é livre
    assert c.get("/meta").status_code == 401
    assert c.get("/meta", headers={"X-API-Token": "errado"}).status_code == 401
    assert c.get("/meta", headers={"X-API-Token": "segredo"}).status_code == 200


def test_pareto_devolve_fronteira_e_tres_opcoes():
    d = post(client(), "/pareto", {"profile": "video"}).get_json()
    assert d["ok"] and len(d["fronteira"]) >= 3 and set(d["opcoes"]) == {"economica", "equilibrada", "maxima"}


def test_chat_local_mantem_sessao_e_reset_apaga():
    c = client(agent_factory=lambda cat: agent.Agent(cat, method="greedy"))
    sid = "sessao-xyz789"

    def chat(message):
        return post(c, "/chat", {"session_id": sid, "message": message}).get_json()

    assert "orçamento" in chat("Monte um PC para jogar")["resposta"]
    result = chat("6 mil")
    assert result["ok"] and result["ferramentas"] == ["montar_pc"]
    assert result["alerta_valores_brl"] == []
    assert post(c, "/chat/reset", {"session_id": sid}).get_json()["ok"]
    result = chat("6 mil")
    assert result["ferramentas"] == [] and "uso principal" in result["resposta"]


def test_chat_valida_sessao_e_mensagem():
    c = client()
    assert post(c, "/chat", {"session_id": "../etc", "message": "oi"}).status_code == 400
    assert post(c, "/chat", {"session_id": "sessao-abc123", "message": "   "}).status_code == 400
    assert post(c, "/chat", {"session_id": "sessao-abc123", "message": "x" * 2001}).status_code == 400


def test_chat_erro_do_agente_nao_vaza_detalhes():
    class Boom:
        def chat(self, message):
            raise RuntimeError("DETALHE_INTERNO")

    c = client(agent_factory=lambda cat: Boom())
    r = post(c, "/chat", {"session_id": "sessao-abc123", "message": "oi"})
    assert r.status_code == 500 and "DETALHE_INTERNO" not in r.get_data(as_text=True)
