"""Respostas técnicas locais do consultor."""
import re

from src import nlu

TOPICS = {
    "cpu": "O processador executa tarefas gerais. Para escolher um, confira o socket da placa-mãe e a lista de CPUs suportadas para a versão da BIOS.",
    "gpu": "A placa de vídeo acelera jogos e renderização. Confira o comprimento e a espessura da placa, o espaço do gabinete e os conectores e a potência indicados pelo fabricante.",
    "ram": "RAM é a memória de trabalho do PC. A placa-mãe precisa oferecer suporte ao tipo, como DDR4 ou DDR5. Para dois módulos, consulte o manual para saber quais slots usar.",
    "ssd": "O SSD guarda o sistema e os arquivos. M.2 é um formato físico. Confira se o slot aceita o protocolo do SSD, como NVMe/PCIe ou SATA.",
    "psu": "A fonte precisa atender ao consumo da montagem e aos requisitos da GPU. Confira os conectores da placa-mãe, do processador e da GPU. Em fontes modulares, use os cabos aprovados para o modelo exato.",
    "motherboard": "A placa-mãe liga as peças. Confira socket, suporte de BIOS, tipo de RAM, formato do gabinete e conexões para armazenamento.",
    "case": "O gabinete precisa acomodar a placa-mãe, a GPU e o cooler. Considere também o espaço para cabos e o fluxo de ar.",
}

INSTALL = {
    "ram": "Com a fonte desligada e desconectada, confira no manual os slots recomendados. Abra as travas, alinhe o recorte do módulo e pressione de maneira uniforme até travar.",
    "gpu": "Com o PC desconectado, use o slot PCIe indicado no manual, remova as tampas correspondentes do gabinete, encaixe a placa e fixe-a com parafusos. Conecte a alimentação indicada pelo fabricante e ligue o monitor à placa.",
    "ssd": "Para um SSD M.2, confira o slot e o protocolo aceito. Posicione o espaçador de acordo com o comprimento do SSD, encaixe o módulo e fixe-o conforme o manual.",
    "cpu": "Confirme o socket e o suporte da BIOS. Abra a trava do socket, alinhe as marcas do processador e apoie-o sem forçar. Feche a trava e instale o cooler conforme o manual.",
    "psu": "Com a fonte desconectada, fixe-a no gabinete conforme o manual e ligue os cabos da placa-mãe, CPU e GPU nas conexões corretas. Use cabos compatíveis com o modelo exato da fonte.",
}

ASSEMBLY = """**Como montar o PC**

1. Separe os manuais e trabalhe com a fonte desligada e desconectada da tomada.
2. Fora do gabinete, instale CPU, RAM e SSD M.2 na placa-mãe, seguindo a orientação das peças e os slots indicados.
3. Instale o cooler conforme o manual. Se ele tiver pasta térmica pré-aplicada, use essa aplicação. Conecte o cabo do cooler ao conector indicado para CPU.
4. Confira os espaçadores do gabinete, fixe a placa-mãe e instale a fonte.
5. Encaixe e fixe a GPU. Ligue os cabos de energia, do painel frontal e das ventoinhas conforme os manuais. Confira se todos os conectores de energia estão totalmente encaixados.
6. Conecte o monitor à GPU, ligue o PC e entre na BIOS para verificar se CPU, RAM e SSD foram reconhecidos.

Posso detalhar uma etapa. Por exemplo, pergunte “como instalo a RAM?”.
"""


def answer(text, build=None, previous_topic=None):
    if re.fullmatch(r"(?:oi|ola|opa|e ai|bom dia|boa tarde|boa noite)(?:[\s,!.?]+(?:tudo bem\??)?)?", text):
        greeting = next((s for s in ("bom dia", "boa tarde", "boa noite") if text.startswith(s)), "Olá")
        return f"{greeting.capitalize()}! Posso te ajudar a escolher peças, verificar uma montagem ou instalar um componente.", None
    if re.fullmatch(r"(?:valeu|obrigad[oa]|muito obrigad[oa])[!. ]*", text):
        return "De nada! Se quiser, podemos continuar de onde paramos.", None

    if re.search(r"\b(?:quanto (?:ficou|deu)(?: o total)?|qual (?:foi|e) o (?:total|preco dessa montagem)|quanto custa (?:esse pc|essa montagem))\b", text):
        return ("O total da última montagem é {total}." if build else
                "Ainda não sugeri uma montagem nesta conversa. Qual é seu orçamento e uso principal?"), None

    cats = nlu.matches(text, nlu.CATEGORIES)
    question = re.search(r"\b(?:como|por que|pra que|para que|o que|qual|onde|serve|funciona|compativel|compatibilidade|aguenta)\b", text)
    has_build = re.search(r"\b(?:montar|instalar|monto|monta|montagem|passo a passo)\b", text)
    if has_build and re.search(r"\b(?:como|passo a passo|me ensin\w*)\b", text) and not cats:
        parts = ""
        if build:
            parts = "\n**Peças da nossa última montagem**\n\n" + "\n".join(
                f"- {part['categoria']}: {part['nome']}" for part in build["pecas"]
            ) + "\n\n"
        return ASSEMBLY + parts, None
    if question and not nlu.amounts(text) and not re.search(r"\b(?:compar\w*|list\w*|busqu\w*|procur\w*)\b", text):
        topic = cats[0] if len(cats) == 1 else None
        if not cats and previous_topic and re.search(r"\b(?:iss[oa]|el[ea]|ess[ea]|aquel[ea])\b", text):
            topic = previous_topic
        if topic:
            install = re.search(r"\b(?:instal\w*|encaix\w*|coloc\w*)\b", text)
            if install and topic in INSTALL:
                return INSTALL[topic], topic
            return TOPICS[topic], topic
        if "gargalo" in text:
            return "Há gargalo quando uma peça limita o desempenho da outra naquela tarefa. Em jogos, isso depende também da resolução e das configurações. Me diga quais peças e qual uso você tem em mente.", None
        if len(cats) > 1 or "compatibilidade" in text:
            return ("Para verificar compatibilidade entre modelos específicos, preciso dos nomes completos das peças. "
                    "Você também pode selecionar as peças na página Carrinhos da interface PHP para executar as regras do catálogo."), None
    return None, None
