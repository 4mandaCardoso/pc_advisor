"""Busca por similaridade na base técnica e opcionalmente redige com Ollama local."""
from functools import lru_cache
import os

import requests
from sklearn.feature_extraction.text import TfidfVectorizer

from src import advisor_feedback, nlu

DOCUMENTS = (
    ("oque e memoria ram para que serve diferença memória ram ssd", "A RAM é a área de trabalho temporária do computador. Enquanto você joga, o jogo guarda ali dados que a CPU precisa acessar rapidamente. Ao desligar o PC, esses dados se perdem. O SSD guarda arquivos e programas mesmo depois de desligar. Mais RAM ajuda quando a memória disponível fica cheia, mas o ganho depende do uso."),
    ("misturar ddr4 ddr5 compatibilidade memória ram placa mãe", "DDR4 e DDR5 são gerações diferentes e têm encaixes e requisitos próprios. Confira a especificação e a lista de memórias validadas para o modelo exato da placa-mãe."),
    ("qual manual como achar onde baixar manual placa mae pdf slots ram", "Para slots de RAM, espaçadores e conectores do painel frontal, consulte o manual da placa-mãe. Procure o modelo exato na página de suporte do fabricante e abra a seção Manual ou Downloads. Para cooler, fonte e gabinete, use também o manual da peça correspondente."),
    ("pc nao liga tela preta sem imagem depois de montar", "Desligue e desconecte a fonte antes de tocar nas peças. Confira se o monitor está na entrada correta e conectado à saída da GPU indicada para a configuração. Revise a alimentação da placa-mãe e da CPU, o encaixe da RAM e os LEDs de diagnóstico descritos no manual. Me diga o modelo da placa-mãe e qual LED fica aceso."),
    ("diferença processador cpu placa de vídeo gpu", "A CPU é o processador geral do computador. A GPU acelera operações paralelas, como desenho de gráficos, renderização e certos modelos de IA. Sua importância depende do programa que você usa."),
    ("ssd nvme sata m2 armazenamento diferença", "M.2 é o formato físico. Um SSD M.2 pode usar NVMe sobre PCIe ou SATA. Consulte o manual da placa-mãe para confirmar quais protocolos cada slot suporta."),
    ("fonte watts potência fonte placa de video gpu pcie conectores", "Some a demanda da montagem e confira o requisito recomendado pelo fabricante da GPU. Confirme também os conectores disponíveis e a orientação sobre cabos para os modelos exatos da placa e da fonte."),
    ("bios para que serve atualizar compatibilidade processador", "A BIOS/UEFI inicializa o hardware e dá início ao sistema operacional. A placa-mãe pode precisar de uma versão específica para suportar determinado processador. Confira a lista de suporte do fabricante antes de decidir atualizar."),
    ("pasta térmica cooler processador cpu temperatura esquentando", "A pasta térmica melhora o contato entre o processador e o cooler. Se o cooler vier com pasta pré-aplicada, siga as instruções dele. Temperaturas altas também podem vir de encaixe, ventilação e carga de trabalho."),
)


def clean(text):
    import re
    return re.sub(r"\b(?:oq|oque)\b", "o que", nlu.normalize(text))


@lru_cache(maxsize=3)
def index(corrections):
    docs = DOCUMENTS + corrections
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))
    vectors = vectorizer.fit_transform([clean(question) for question, _ in docs])
    return docs, vectorizer, vectors


def retrieve(question):
    docs, model, vectors = index(advisor_feedback.corrections())
    query = model.transform([clean(question)])
    scores = (vectors @ query.T).toarray().ravel()
    ranked = scores.argsort()[::-1]
    best = ranked[0]
    if best >= len(DOCUMENTS) and scores[best] >= 0.76:
        return docs[best][1], True
    best = max(range(len(DOCUMENTS)), key=lambda i: scores[i])
    if scores[best] >= 0.37:
        return docs[best][1], False
    return None, False


def generate(question, history, reference, build):
    model = os.environ.get("PC_ADVISOR_OLLAMA_MODEL", "").strip()
    if not model:
        return None
    parts = ", ".join(p["nome"] for p in build["pecas"]) if build else "Nenhuma montagem."
    rules = (
        "Você é o PC Advisor, especialista em PCs. Responda em português brasileiro, como em uma conversa. "
        "Use as últimas mensagens para resolver referências. Peça detalhes quando houver ambiguidade. "
        "Não invente compatibilidade, preços, links ou especificações. Peça o modelo exato e sugira consultar "
        "o manual oficial quando precisar de confirmação técnica. Não diga que executou ações. "
        "Você pode explicar dúvidas técnicas gerais e admitir incerteza. "
        f"Peças da última montagem: {parts}. Referência técnica para esta pergunta: {reference or 'indisponível'}."
    )
    try:
        result = requests.post("http://127.0.0.1:11434/api/chat",
                               json={"model": model, "stream": False, "messages": [
                                   {"role": "system", "content": rules}, *history[-8:],
                                   {"role": "user", "content": question}]}, timeout=(2, 28))
        result.raise_for_status()
        return result.json()["message"]["content"].strip() or None
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        return None
