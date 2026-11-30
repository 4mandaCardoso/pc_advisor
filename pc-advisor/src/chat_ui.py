"""Interface de conversa para o agente local."""
import logging

import streamlit as st

import config
from src import advisor_feedback, cart_ui, pc_help
from src import agent as agent_mod
from src.online_quotes import online_quotes
from src.profiles import PROFILES

STARTERS = {
    "Montar para jogos": "Monte um PC para jogar até R$ 6.000",
    "Comparar montagens": "Compare opções para edição de vídeo",
    "Como montar um PC": "Como montar um PC?",
}

OPTION_LABELS = {
    "economica": "Econômica",
    "equilibrada": "Equilibrada",
    "maxima": "Maior desempenho",
}

STYLE = """
<style>
.stApp {
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='144' height='124'%3E%3Cg opacity='.08' fill='none' stroke='white' stroke-width='1.6' stroke-linecap='round'%3E%3Cpath d='M22 18h25v17H22zM34 35v5m-8 0h16m11-20h7v20h-7zM91 76h25v17H91zM103 93v5m-8 0h16m11-20h7v20h-7z'/%3E%3C/g%3E%3C/svg%3E"),
                    linear-gradient(145deg, #10263e, #111832 48%, #21173a);
  background-attachment: fixed;
  color: #e9f1fa;
}
[data-testid="stSidebar"] { background: #101e30; }
[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 1020px; padding-top: 3.8rem; }
.st-key-agent_intro {
  background: linear-gradient(115deg, #173659, #282454 76%, #32224d);
  border: 1px solid #2c445e;
  border-radius: 22px;
  padding: clamp(1rem, 4vw, 2.5rem);
}
.st-key-agent_intro h1 { letter-spacing: -.04em; }
.st-key-agent_intro p { color: #bbccdf; }
[data-testid="stChatMessage"] { border-radius: 16px; padding: .85rem 1rem; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: linear-gradient(120deg, #214768, #383065); max-width: 88%; margin-left: auto;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {
  background: linear-gradient(120deg, #12283e, #222441); border: 1px solid #263e55;
}

.st-key-agent_starters button { min-height: 3.2rem; }
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p,
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] li,
[data-testid="stChatMessage"] [data-testid="stText"] { font-size: 19px; line-height: 1.65; }
[data-testid="stChatMessage"] [data-testid="stText"] { white-space: pre-wrap; overflow-wrap: anywhere; }
[data-testid="stChatInput"] textarea { font-size: 18px; }
[data-testid="stCaptionContainer"] p { font-size: .95rem; }
</style>
"""


def _bubble(role):
    avatar = str(config.ROOT / "assets" / "advisor-logo.svg") if role == "assistant" else None
    return st.chat_message(role, avatar=avatar)


def _diagram():
    st.image(str(config.ROOT / "assets" / "pc-diagrama.svg"),
             caption="Diagrama ilustrativo. O gabinete e a posição das peças podem variar.")


def _build_card(result, key, allow_add_part=True):
    left, right = st.columns(2)
    left.metric("Custo total", agent_mod.brl(result["custo_total_brl"]))
    right.metric("Nota no catálogo", f'{result["nota_do_perfil_0_100"]:g} / 100')
    with st.expander("Ver peças, preços e fontes"):
        st.dataframe([
            {
                "Categoria": part["categoria"],
                "Peça": part["nome"],
                "Preço": agent_mod.brl(part["preco_brl"]),
                "Fonte": part["fonte_preco"] or "Não informada",
                "Data": part["data_preco"] or "Não informada",
            }
            for part in result["pecas"]
        ], hide_index=True)
    if allow_add_part:
        _add_part(result, key)
    low, high = result["nota_faixa_provavel"]
    st.caption(f"Faixa estimada da nota de {low:g} a {high:g}.")
    for warning in result["avisos"]:
        st.warning(warning)
    _quotes(result, key)


def _add_part(result, key):
    entries = cart_ui.list_carts()
    if entries:
        with st.expander("Adicionar peça ao carrinho"):
            target = st.selectbox("Destino", list(entries),
                                  format_func=lambda k: f"{entries[k]['name']} · #{k}",
                                  key=f"destination_{key}")
            index = st.selectbox("Peça para fixar", range(len(result["pecas"])),
                                 format_func=lambda i: result["pecas"][i]["nome"],
                                 key=f"part_{key}")
            if st.button("Adicionar ao carrinho", key=f"add_{key}",
                         help="Substitui a peça dessa categoria se o carrinho já tiver uma."):
                cart_ui.add_part(target, result["pecas"][index])
                st.success("Peça fixada. Abra Carrinhos para ver os avisos e completar a montagem.")
    else:
        st.caption("Crie um carrinho na barra lateral para fixar peças desta recomendação.")


def _quotes(result, key):
    if st.button("Consultar preços agora", key=f"quote_{key}"):
        with st.spinner("Consultando o Mercado Livre..."):
            st.session_state[f"quotes_{key}"] = online_quotes(result["pecas"])
    quotes_payload = st.session_state.get(f"quotes_{key}")
    if quotes_payload:
        quotes, message = quotes_payload
        if not quotes:
            st.warning(message)
            return
        st.caption(message)
        for start in range(0, len(quotes), 3):
            for column, quote in zip(st.columns(3), quotes[start:start + 3]):
                with column, st.container(border=True):
                    if quote["Imagem"]:
                        st.image(quote["Imagem"], caption="Foto do anúncio")
                    else:
                        st.caption("Foto indisponível")
                    st.text(quote["Peça"])
                    st.markdown(f'**{agent_mod.brl(quote["Valor"])}**')
                    st.caption(f'{quote["Fonte"]} · {quote["Consulta"]}')
                    st.link_button("Ver anúncio", quote["Anúncio"])


def _cart_options(catalog, turn, result, index):
    cart = result["cart"]
    st.text(f"Carrinho {cart['name']} · #{cart['id']}")
    st.markdown(turn["text"])
    options = result["opcoes"]
    if turn.get("saved_option"):
        st.success(f"{OPTION_LABELS[turn['saved_option']]} salva no carrinho #{cart['id']}.")
    tabs = st.tabs([OPTION_LABELS[key] for key in options])
    for tab, (key, option) in zip(tabs, options.items()):
        with tab:
            _build_card(option, f"{index}_{key}", allow_add_part=False)
            if st.button("Salvar esta montagem", key=f"save_build_{index}_{key}",
                         disabled=bool(turn.get("saved_option"))):
                try:
                    cart_ui.save_build(catalog, cart, option)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    turn["saved_option"] = key
                    st.rerun()


def _reply(catalog, turn, index):
    with _bubble("assistant"):
        if len(turn["actions"]) == 1:
            name, result = turn["actions"][0]
            if name in {"montar_pc", "dar_feedback"} and "pecas" in result:
                st.markdown("**Montagem recomendada**")
                _build_card(result, index)
                return
            if name == "comparar_opcoes" and result.get("opcoes"):
                st.markdown("**Configurações para comparar**")
                tabs = st.tabs([OPTION_LABELS.get(key, key) for key in result["opcoes"]])
                for tab, (key, option) in zip(tabs, result["opcoes"].items()):
                    with tab:
                        _build_card(option, f"{index}_{key}")
                return
            if name == "comparar_carrinho":
                _cart_options(catalog, turn, result, index)
                return
        if turn["text"].startswith(pc_help.ASSEMBLY):
            _diagram()
            st.markdown(turn["text"])
        else:
            st.markdown(turn["text"])


def render_chat(catalog):
    if not hasattr(st.session_state.get("advisor_agent"), "history"):
        st.session_state.advisor_agent = agent_mod.Agent(catalog)
        st.session_state.advisor_turns = []
    agent = st.session_state.advisor_agent
    turns = st.session_state.advisor_turns
    entries = cart_ui.list_carts()
    cart_ids = [None, *entries]
    previous = st.session_state.get("advisor_active_cart")
    active_id = st.sidebar.selectbox(
        "Carrinho ativo", cart_ids, index=cart_ids.index(previous) if previous in cart_ids else 0,
        key="advisor_cart_selector",
        format_func=lambda key: f"{entries[key]['name']} · #{key}" if key else "Sem carrinho",
    )
    st.session_state.advisor_active_cart = active_id

    if st.sidebar.button("Nova conversa", key="advisor_reset", use_container_width=True):
        st.session_state.advisor_agent = agent_mod.Agent(catalog)
        st.session_state.advisor_turns = []
        for key in list(st.session_state):
            if key.startswith("quotes_"):
                del st.session_state[key]
        st.rerun()

    with st.container(key="agent_intro"):
        st.image(str(config.ROOT / "assets" / "advisor-logo.svg"), width=56)
        st.title("PC Advisor")
        st.markdown("Seu agente local para **montar, comparar e ajustar PCs**.")
        if not turns:
            st.write("Diga o que você quer fazer e quanto pode gastar. Se faltar alguma informação, eu pergunto.")

    starter = None
    if not turns:
        with st.container(key="agent_starters"):
            st.caption("Comece com um pedido")
            for col, (label, prompt) in zip(st.columns(3), STARTERS.items()):
                if col.button(label, use_container_width=True):
                    starter = prompt
    if active_id is not None:
        active = entries[active_id]
        st.caption(f"Orçamento do carrinho {agent_mod.brl(active['budget'])} · "
                   f"{PROFILES[active['profile']]['label']}")
        if st.button("Comparar montagens do carrinho", key="compare_active_cart"):
            starter = agent_mod.CART_PROMPT

    for index, turn in enumerate(turns):
        with _bubble("user"):
            st.text(turn["prompt"])
        _reply(catalog, turn, index)
        _feedback(turn, index)

    prompt = st.chat_input("Qual PC você quer montar?", max_chars=2000) or starter
    if not prompt or not prompt.strip():
        return

    prompt = prompt.strip()
    with _bubble("user"):
        st.text(prompt)
    with _bubble("assistant"):
        with st.spinner("Analisando seu pedido..."):
            try:
                cart = cart_ui.get_cart(catalog, active_id) if active_id is not None else None
                answer = agent.chat(prompt, cart=cart)
                actions = [(name, result) for name, _, result in agent.tool_log]
            except Exception:
                logging.exception("Erro no agente local")
                answer = "Houve um problema ao processar seu pedido. Tente enviar novamente."
                actions = []
    turns.append({"prompt": prompt, "text": answer, "actions": actions})
    st.rerun()


def _feedback(turn, index):
    if turn.get("rated"):
        st.caption("Avaliação salva neste computador.")
        return
    with st.expander("Essa resposta ajudou?"):
        with st.form(f"response_feedback_{index}"):
            rating = st.slider("Nota", 1, 5, 5, key=f"rating_{index}")
            correction = st.text_area("Ensine uma resposta melhor (opcional)", max_chars=2000,
                                      key=f"correction_{index}")
            st.caption("A correção fica neste computador e pode aparecer em perguntas parecidas.")
            if st.form_submit_button("Salvar avaliação"):
                advisor_feedback.save(turn["prompt"], rating, correction)
                turn["rated"] = True
                st.rerun()
