"""Agente de hardware com classificação local e respostas por modelos de texto."""
from datetime import datetime
import re

import config
from src import carts, diagnostics, engine, knowledge, nlu, pareto, pc_help
from src.online_quotes import online_quotes
from src.preferences import UserPrefs
from src.profiles import PROFILES


def result_to_dict(r: engine.Result) -> dict:
    if not r.ok:
        out = {"erro": r.message}
        if r.min_cost:
            out["custo_minimo_brl"] = round(r.min_cost, 2)
        return out
    parts = []
    for cat in config.CATEGORIES:
        p = r.build[cat]
        item = {"id": p["id"], "category_id": cat, "categoria": config.CATEGORY_LABELS[cat], "nome": p["name"],
                "preco_brl": round(p["price_brl"], 2), "fonte_preco": p.get("price_source", ""),
                "data_preco": (p.get("price_date") or "")[:10] or None,
                "faixa_da_peca": p.get("tier_label") or None}
        if cat in ("cpu", "gpu"):
            item["desempenho_indice"] = round(p["perf"])
            item["origem_desempenho"] = p.get("perf_source", "")
        parts.append(item)
    return {
        "pecas": parts, "custo_total_brl": round(r.cost, 2), "orcamento_brl": r.budget,
        "perfil": r.profile, "nota_do_perfil_0_100": round(r.score, 1),
        "nota_faixa_provavel": [round(r.score_range[0], 1), round(r.score_range[1], 1)],
        "faixa": engine.tier(r.score), "notas_por_perfil": r.scores_by_profile,
        "equilibrio_cpu_gpu_0_1": round(r.balance, 2), "avisos": r.warnings,
        "metodo_busca": r.method,
    }


class ToolBox:
    """Executa as operações do catálogo e do motor de montagem."""

    def __init__(self, catalog: engine.Catalog, method="genetic", seed=0):
        self.catalog = catalog
        self.method = method
        self.seed = seed
        self.prefs = None
        self.last = {"orcamento": None, "perfil": None, "risco": 0.0}

    def montar_pc(self, orcamento_brl, perfil, evitar_risco=False):
        if self.prefs is None or self.prefs.profile_name != perfil:
            self.prefs = UserPrefs(perfil)
        self.last = {"orcamento": float(orcamento_brl), "perfil": perfil,
                     "risco": 0.7 if evitar_risco else 0.0}
        return self._solve()

    def comparar_opcoes(self, perfil):
        prefs = self.prefs if self.prefs and self.prefs.profile_name == perfil else UserPrefs(perfil)
        front = pareto.pareto_front(self.catalog, perfil, prefs.weights,
                                    prefs.price_sensitivity, seed=self.seed)
        opts = pareto.pick_options(front)
        return {"perfil": perfil, "pontos_na_fronteira": len(front),
                "opcoes": {k: result_to_dict(r) for k, r in opts.items()}}

    def _solve(self):
        r = engine.solve(self.catalog, self.last["orcamento"], self.last["perfil"], self.method,
                         weights=self.prefs.weights,
                         price_sensitivity=self.prefs.price_sensitivity, seed=self.seed,
                         risk_aversion=self.last["risco"])
        out = result_to_dict(r)
        out["preferencias_aprendidas"] = self.prefs.as_dict()
        return out

    def dar_feedback(self, tipo):
        if self.last["orcamento"] is None:
            return {"erro": "Ainda não há montagem. Peça primeiro um orçamento e um perfil."}
        self.prefs.update(tipo)
        return self._solve()

    def buscar_pecas(self, categoria, preco_max_brl=None, ordenar_por="preco"):
        parts = self.catalog.parts.get(categoria)
        if parts is None:
            return {"erro": f"Categoria desconhecida: {categoria}"}
        if preco_max_brl:
            parts = [p for p in parts if p["price_brl"] <= preco_max_brl]
        key = (lambda p: -(p.get("perf") or 0)) if ordenar_por == "desempenho" \
            else (lambda p: p["price_brl"])
        out = []
        for p in sorted(parts, key=key)[:8]:
            item = {"nome": p["name"], "preco_brl": round(p["price_brl"], 2),
                    "fonte_preco": p.get("price_source", ""),
                    "data_preco": (p.get("price_date") or "")[:10] or None}
            if categoria in ("cpu", "gpu"):
                item["desempenho_indice"] = round(p["perf"])
            out.append(item)
        return {"categoria": categoria, "pecas": out}

    def run(self, name, args):
        fn = {"montar_pc": self.montar_pc, "buscar_pecas": self.buscar_pecas,
              "dar_feedback": self.dar_feedback, "comparar_opcoes": self.comparar_opcoes}.get(name)
        if fn is None:
            return {"erro": f"Ferramenta desconhecida: {name}"}
        try:
            return fn(**args)
        except Exception as e:
            return {"erro": f"Falha ao executar {name}: {e}"}


def brl(value):
    formatted = f"{value:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"R$ {formatted}"


def part_line(part):
    source = part["fonte_preco"] or "fonte não informada"
    date = part["data_preco"] or "data não informada"
    return f"{part['nome']} — {brl(part['preco_brl'])} ({source}, {date})"


def build_text(out):
    low, high = out["nota_faixa_provavel"]
    lines = [
        f"{PROFILES[out['perfil']]['label']} — total {brl(out['custo_total_brl'])}",
        f"Nota relativa ao catálogo: {out['nota_do_perfil_0_100']:g}/100 "
        f"(faixa estimada: {low:g} a {high:g}).",
    ]
    lines.extend(f"{part['categoria']} — {part_line(part)}" for part in out["pecas"])
    lines.extend(out["avisos"])
    return "\n".join(lines)


HELP = ("Posso montar um PC de mesa, comparar configurações, buscar peças e ajustar uma "
        "montagem. Experimente: “Monte um PC para jogar até R$ 6.000” ou "
        "“Liste GPUs até R$ 2.000”.")

CART_PROMPT = "Compare montagens para o meu carrinho"


class Agent:
    def __init__(self, catalog: engine.Catalog, method="genetic"):
        self.tools = ToolBox(catalog, method=method)
        self.tool_log = []
        self.last_audit = []
        self.pending = None
        self.profile = None
        self.budget = None
        self.cautious = False
        self.last_build = None
        self.topic = None
        self.diagnosis = None
        self.history = []

    def chat(self, user_text, cart=None):
        answer = self._chat(user_text, cart)
        history = getattr(self, "history", [])
        self.history = (history + [{"role": "user", "content": user_text},
                                   {"role": "assistant", "content": answer}])[-8:]
        return answer

    def _explain(self, question, reference=None):
        return (knowledge.generate(question, getattr(self, "history", []), reference, self.last_build)
                or reference
                or "Posso investigar isso com você. Qual peça, modelo ou etapa da montagem você quer entender?")

    def _chat(self, user_text, cart):
        self.tool_log.clear()
        self.last_audit.clear()
        text = knowledge.clean(user_text).strip()
        if re.search(r"\bcarrinho\b", text) and not nlu.out_of_scope(text):
            if cart is None:
                return "Selecione um carrinho no chat. Se ainda não criou um, abra Carrinhos na barra lateral."
            if re.search(r"\b(?:falta\w*|quais pecas|compativ\w*|incompativ\w*|serve|subtotal|quanto)\b", text):
                return self._cart_status(cart)
            if re.search(r"\b(?:mont\w*|compar\w*|complet\w*|opcoes|sug\w*)\b", text):
                return self._compare_cart(cart, nlu.amounts(text))
        if re.search(r"\b(?:precos? (?:atuais|atualizado[s]?|de hoje|agora)|cotacao)\b", text):
            if not self.last_build:
                return "Para consultar os preços dos anúncios, primeiro vamos escolher uma montagem. Qual é seu orçamento e uso principal?"
            quotes, message = online_quotes(self.last_build["pecas"])
            return "\n".join([message] + [
                f'{quote["Peça"]}: {brl(quote["Valor"])} ({quote["Fonte"]}, '
                f'{quote["Consulta"]}) — {quote["Anúncio"]}'
                for quote in quotes
            ])
        now = datetime.now().astimezone()
        if re.fullmatch(r"(?:oi|ola|opa|e ai|bom dia|boa tarde|boa noite)(?:[\s,!.?]+(?:tudo bem\??)?)?", text):
            greeting = "Bom dia" if now.hour < 12 else "Boa tarde" if now.hour < 18 else "Boa noite"
            return f"{greeting}! Tudo bem? Em que posso te ajudar com seu PC?"
        if re.search(r"\b(?:que horas|hora atual|data de hoje|que dia e hoje)\b", text):
            return f"Pelo relógio deste computador, hoje é {now:%d/%m/%Y} e são {now:%H:%M}."
        learned, corrected = knowledge.retrieve(user_text)
        if corrected:
            return learned
        self.diagnosis, diagnosis_reply = diagnostics.respond(text, getattr(self, "diagnosis", None))
        if diagnosis_reply:
            self.pending = None
            return diagnosis_reply
        if re.search(r"\bmanual\b", text) and re.search(r"\b(?:qual|onde|acho|encontro|baixar|link)\b", text):
            reference = knowledge.DOCUMENTS[2][1]
            if self.last_build:
                board = next((p["nome"] for p in self.last_build["pecas"]
                              if p.get("category_id") == "motherboard"), None)
                if board:
                    reference += f" Na nossa montagem, procure o manual de **{board}**."
            return self._explain(user_text, reference)
        reply, topic = pc_help.answer(text, self.last_build, self.topic)
        if topic:
            self.topic = topic
        if reply:
            if "{total}" in reply:
                return reply.format(total=brl(self.last_build["custo_total_brl"]))
            if reply.startswith(pc_help.ASSEMBLY):
                return reply
            return self._explain(user_text, learned or reply) if topic else reply
        if nlu.out_of_scope(text):
            return HELP
        if not nlu.amounts(text) and re.match(
                r"^(?:como|por que|qual|quais|o que|pode explicar|pode aprofundar|me explica)\b", text
        ) and not re.search(r"\b(?:compar\w*|list\w*|busqu\w*|procur\w*)\b", text):
            return self._explain(user_text, learned)
        intent = nlu.interpret(user_text)

        cats = nlu.matches(text, nlu.CATEGORIES)
        profiles = nlu.matches(text, nlu.PROFILES)
        values = nlu.amounts(text)
        feedback = nlu.matches(text, nlu.FEEDBACK)
        if re.search(r"\b(?:compar\w*|pareto|sem orcamento)\b", text):
            intent = "comparar"
        elif re.search(r"\b(?:list\w*|busqu\w*|procur\w*)\b", text):
            intent = "buscar"
        elif feedback and not values:
            if cart is not None:
                return ("Para mudar uma peça fixada, abra Carrinhos. Você pode comparar de novo "
                        "depois de salvar a mudança.")
            return self.execute("dar_feedback", tipo=feedback[0])
        elif self.pending and (values or profiles or cats) and not re.search(r"\bmont\w*\b", text):
            intent = self.pending
        elif cats and not profiles and values and not re.search(r"\b(?:pc|computador|mont\w*)\b", text):
            intent = "buscar"
        elif values or re.search(r"\b(?:mont\w*|pc|computador)\b", text):
            intent = "montar"

        if intent in {"ajuda", "indefinido", "ajustar", "outro"}:
            return self._explain(user_text, learned)
        if cart is not None and intent in {"montar", "comparar"}:
            return self._compare_cart(cart, values)
        self.pending = intent
        if intent in {"montar", "buscar"}:
            if len(values) > 1:
                return "Qual dos valores devo usar como limite em reais?"
            if values and not 0 < values[0] <= 1_000_000:
                return "Informe um limite em reais maior que zero e de até um milhão."
        if intent == "buscar":
            if len(cats) != 1:
                return "Qual categoria você quer consultar? Por exemplo: GPU, processador ou SSD."
            self.pending = None
            order = "desempenho" if "desempenho" in text and cats[0] in {"cpu", "gpu"} else "preco"
            return self.execute("buscar_pecas", categoria=cats[0],
                                preco_max_brl=values[0] if values else None, ordenar_por=order)

        if intent == "montar":
            if values:
                self.budget = values[0]
            if re.search(r"\b(?:sem cautela|risco normal)\b", text):
                self.cautious = False
            elif re.search(r"\b(?:cautela|cautelos[oa]|menor risco)\b", text):
                self.cautious = True
        if len(profiles) > 1:
            self.profile = None
            return "Qual uso devo priorizar? Jogos, edição de vídeo, programação ou IA local?"
        if profiles:
            self.profile = profiles[0]
        if self.profile is None:
            return "Qual será o uso principal? Jogos, edição de vídeo, programação ou IA local?"
        if intent == "montar" and self.budget is None:
            return "Qual é o orçamento máximo em reais? Se preferir, escreva “compare opções”."
        self.pending = None
        if intent == "comparar":
            return self.execute("comparar_opcoes", perfil=self.profile)
        return self.execute("montar_pc", orcamento_brl=self.budget,
                            perfil=self.profile, evitar_risco=self.cautious)

    def _cart_status(self, cart):
        names = [next((part["name"] for part in cart["options"][category]
                       if part["id"] == part_id), part_id)
                 for category, part_id in cart["selected"].items()]
        missing = [config.CATEGORY_LABELS[category] for category in engine.ORDER
                   if category not in cart["selected"]]
        lines = [
            f"Peças fixadas: {', '.join(names) or 'nenhuma'}.",
            f"Faltam: {', '.join(missing)}." if missing else "Todas as categorias estão preenchidas.",
            f"Subtotal no catálogo: {brl(cart['subtotal'])}.",
        ]
        if cart["selected"] and not cart["errors"]:
            lines.append("As verificações disponíveis não apontaram conflitos nas peças fixadas.")
        return "\n\n".join([*lines, *cart["errors"], *cart["pending"]])

    def _compare_cart(self, cart, values):
        if len(values) > 1:
            return "Qual dos valores devo usar como limite em reais?"
        if values and not 0 < values[0] <= 1_000_000:
            return "Informe um limite em reais maior que zero e de até um milhão."
        self.pending = None
        budget = min(cart["budget"], values[0]) if values else cart["budget"]
        options, limited, error = carts.compare_builds(self.tools.catalog, cart, budget)
        if error:
            return error
        self.tool_log.append(("comparar_carrinho", {}, {
            "cart": {key: cart[key] for key in ("id", "name", "budget", "profile", "selected")},
            "opcoes": {key: result_to_dict(result) for key, result in options.items()},
        }))
        profile = PROFILES[cart["profile"]]["label"]
        summary = (f"Montagens para **{profile}** até **{brl(budget)}**, "
                   f"preservando as {len(cart['selected'])} peça(s) fixada(s).")
        if limited:
            summary += " A busca atingiu o limite de combinações. Estas são as melhores opções encontradas."
        return summary

    def execute(self, name, **args):
        out = self.tools.run(name, args)
        self.tool_log.append((name, args, out))
        if "erro" in out:
            minimum = out.get("custo_minimo_brl")
            if minimum:
                return f"Orçamento insuficiente. Mínimo no catálogo: {brl(minimum)}."
            return out["erro"]
        if name == "buscar_pecas":
            lines = [f"• {part_line(part)}" for part in out["pecas"]]
            return "\n".join(lines) or "Nenhuma peça dessa categoria atende ao limite informado."
        if name == "comparar_opcoes":
            labels = {"economica": "Econômica", "equilibrada": "Equilibrada", "maxima": "Máxima"}
            return "\n\n".join(f"{labels[key]}\n{build_text(option)}"
                               for key, option in out["opcoes"].items()) or "Nenhuma opção disponível."
        self.last_build = out
        return build_text(out)
