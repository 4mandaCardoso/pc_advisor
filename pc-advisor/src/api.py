"""API HTTP (Flask) que expõe o motor de montagem para a interface web em PHP.

  GET  /health        -> {"ok": true}
  GET  /meta          -> perfis, algoritmos, custo mínimo, se o chat está ativo
  POST /build         -> {budget, profile, method?, cautious?}   monta um PC
  POST /pareto        -> {profile}                               3 opções + fronteira
  POST /chat          -> {session_id, message}                   conversa com o agente local
  POST /chat/reset    -> {session_id}                            apaga a conversa

Segurança (importante):
  * escuta só em 127.0.0.1 (a interface PHP roda na mesma máquina); NÃO exponha esta porta na
    internet;
  * se PCADV_API_TOKEN estiver definido, toda rota (menos /health) exige o cabeçalho X-API-Token;
  * valida todas as entradas (tipos, limites, tamanho do corpo) e nunca devolve erros internos
    nem chaves ao cliente.

Rodar:  python -m src.api
"""
import hmac
import logging
import math
import os
import re
import threading
from collections import OrderedDict

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from src import agent as agent_mod
from src import catalog as cat_mod
from src import carts, engine, pareto
from src.profiles import PROFILES

log = logging.getLogger("pcadvisor.api")
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
MAX_SESSIONS = 200
MAX_MESSAGE_CHARS = 2000
MAX_BUDGET = 1_000_000


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def _json_body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError("Corpo da requisição deve ser um objeto JSON.")
    return body


def _budget(body):
    v = body.get("budget")
    if isinstance(v, bool):
        raise ApiError("Orçamento inválido.")
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ApiError("Orçamento inválido.")
    if not math.isfinite(v) or v <= 0 or v > MAX_BUDGET:
        raise ApiError(f"Orçamento deve estar entre 1 e {MAX_BUDGET:,} reais.".replace(",", "."))
    return v


def _profile(body):
    p = body.get("profile")
    if not isinstance(p, str) or p not in PROFILES:
        raise ApiError(f"Perfil inválido. Opções: {list(PROFILES)}")
    return p


def _session_id(body):
    sid = body.get("session_id")
    if not isinstance(sid, str) or not SESSION_RE.match(sid):
        raise ApiError("session_id inválido (use 8 a 64 letras, números, '-' ou '_').")
    return sid


def create_app(catalog=None, agent_factory=None, token=None):
    """`catalog` e `agent_factory` são injetáveis para teste. `token=None` lê PCADV_API_TOKEN."""
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024
    state = {"catalog": catalog}
    sessions = OrderedDict()           # session_id -> (Agent, Lock)
    sessions_lock = threading.Lock()

    def get_catalog():
        if state["catalog"] is None:
            state["catalog"] = engine.Catalog(cat_mod.load_catalog())
        _ = state["catalog"].cheapest   # calcula uma vez, antes de atender várias requisições
        return state["catalog"]

    factory = agent_factory if agent_factory is not None else agent_mod.Agent

    @app.before_request
    def check_token():
        expected = token if token is not None else os.getenv("PCADV_API_TOKEN", "")
        if expected and request.endpoint != "health":
            got = request.headers.get("X-API-Token", "")
            if not hmac.compare_digest(got.encode(), expected.encode()):
                raise ApiError("Não autorizado.", 401)

    @app.errorhandler(ApiError)
    def on_api_error(e):
        return jsonify({"ok": False, "erro": e.message}), e.status

    @app.errorhandler(HTTPException)
    def on_http_error(e):
        msg = "Corpo da requisição grande demais." if e.code == 413 else e.name
        return jsonify({"ok": False, "erro": msg}), e.code

    @app.errorhandler(Exception)
    def on_error(e):
        log.exception("erro inesperado")
        return jsonify({"ok": False, "erro": "Erro interno do servidor."}), 500

    @app.get("/health")
    def health():
        return jsonify({"ok": True})

    @app.get("/meta")
    def meta():
        cat = get_catalog()
        examples = any(p.get("price_source") == "exemplo"
                       for parts in cat.parts.values() for p in parts)
        return jsonify({
            "ok": True,
            "perfis": {k: v["label"] for k, v in PROFILES.items()},
            "metodos": list(engine.METHODS),
            "custo_minimo_brl": round(engine.build_cost(cat.cheapest), 2),
            "n_pecas": sum(len(v) for v in cat.parts.values()),
            "chat_ativo": True,
            "precos_de_exemplo": examples,
        })

    @app.post("/build")
    def build():
        body = _json_body()
        budget, profile = _budget(body), _profile(body)
        method = body.get("method", "genetic")
        if method not in engine.METHODS:
            raise ApiError(f"Algoritmo inválido. Opções: {list(engine.METHODS)}")
        cautious = bool(body.get("cautious", False))
        r = engine.solve(get_catalog(), budget, profile, method,
                         risk_aversion=0.7 if cautious else 0.0)
        out = agent_mod.result_to_dict(r)
        if r.ok:
            out["componentes"] = {k: round(v, 3) for k, v in r.components.items()}
            out["tempo_ms"] = round(r.seconds * 1000)
        return jsonify({"ok": r.ok, **out})

    @app.post("/pareto")
    def pareto_route():
        profile = _profile(_json_body())
        cat = get_catalog()
        front = pareto.pareto_front(cat, profile)
        opts = pareto.pick_options(front)
        return jsonify({
            "ok": True, "perfil": profile,
            "fronteira": [{"custo": round(r.cost, 2), "nota": round(r.score, 1)} for r in front],
            "opcoes": {k: agent_mod.result_to_dict(r) for k, r in opts.items()},
        })

    @app.post("/chat")
    def chat():
        body = _json_body()
        sid = _session_id(body)
        msg = body.get("message")
        if not isinstance(msg, str) or not msg.strip():
            raise ApiError("Mensagem vazia.")
        if len(msg) > MAX_MESSAGE_CHARS:
            raise ApiError(f"Mensagem longa demais (máximo {MAX_MESSAGE_CHARS} caracteres).")
        with sessions_lock:
            if sid not in sessions:
                sessions[sid] = (factory(get_catalog()), threading.Lock())
                while len(sessions) > MAX_SESSIONS:
                    sessions.popitem(last=False)
            sessions.move_to_end(sid)
            agent, lock = sessions[sid]
        with lock:
            try:
                reply = agent.chat(msg.strip())
            except Exception:
                log.exception("falha no agente local")
                return jsonify({"ok": False, "erro": "Falha ao processar a mensagem no agente local."}), 500
            used = [name for name, _, _ in agent.tool_log]
            audit = list(agent.last_audit)
        return jsonify({"ok": True, "resposta": reply, "ferramentas": used,
                        "alerta_valores_brl": audit})

    @app.post("/chat/reset")
    def chat_reset():
        sid = _session_id(_json_body())
        with sessions_lock:
            sessions.pop(sid, None)
        return jsonify({"ok": True})

    carts.register(app, get_catalog, _json_body, _budget, _profile, ApiError,
                   agent_mod.result_to_dict)
    return app


def main():
    logging.basicConfig(level=logging.INFO)
    app = create_app()
    port = int(os.getenv("PCADV_API_PORT", "8000"))
    print(f"API em http://127.0.0.1:{port}  (Ctrl+C para parar)")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
