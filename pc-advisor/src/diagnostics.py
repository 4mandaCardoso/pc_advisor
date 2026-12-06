"""Triagem de inicialização baseada nas pistas informadas na conversa."""
from dataclasses import dataclass
import re

from src import nlu


START = (r"\b(?:pc|computador|desktop|notebook|laptop|maquina)\b.{0,24}"
         r"\b(?:nao (?:liga|inicia|da partida)|parou de ligar)\b"
         r"|^(?:nao (?:liga|inicia|da partida)|parou de ligar)(?: mais|[.!? ]*$)")
OTHER_TASK = (r"^(?:(?:eu )?(?:quero|preciso (?:de|que voce))\s+)?"
              r"(?:mont(?:ar|e|a)|compar(?:ar|e|a)|list(?:ar|e|a)|busc(?:ar|a)|"
              r"busque|procur(?:ar|e|a)|cot(?:ar|e|a))\b")
SIGNS = {
    "restart": r"(?:liga|gira\w*) e (?:logo )?(?:desliga|para\w*)|(?:desliga|reinicia) em seguida|reinicia em loop",
    "no_power": (r"nada acontece|sem (?:sinal|sinais) de (?:vida|energia)|sem (?:luz\w*|bipes?|ventoinhas?)|"
                 r"(?:nao|nem) (?:acende\w*|gira\w*)(?: (?:nada|nenhum\w*|nem)\b|[.!? ]*$)"
                 r"|nenhum[a]? (?:luz|led|ventoinha|bipe)"),
    "boot": (r"nao (?:inicia|carrega) (?:o )?(?:windows|sistema)|"
             r"(?:trava|travou|para|parou|preso|fica) (?:no|na) (?:logo\w*|tela de logo\w*)"),
    "video": (r"sem (?:video|imagem)|tela (?:(?:fica|esta|continua|permanece) )?(?:preta|escura)|"
              r"nao (?:da|tem|aparece) (?:video|imagem)|"
              r"(?:monitor|tela)\b.{0,28}\bsem sinal"),
    "powered": (r"(?:ventoinhas?|coolers?|fans?) (?:gira\w*|roda\w*|liga\w*)|"
                r"(?:luzes?|leds?) (?:acend\w*|liga\w*)|(?<!nao )(?<!nem )acende (?:a |uma )?(?:luz|led)"),
}
BOOT_ERROR = r"\b(?:no bootable device|operating system not found|dispositivo de boot nao encontrado)\b"
RAM_CHANGE = (r"\b(?:troquei|instalei|coloquei|adicionei|mudei)\b.{0,32}"
              r"\b(?:ram|memoria|pentes?|modulos?)\b")
LED_DRAM = r"\b(?:led|luz|indicador)\s+(?:de\s+)?dram\b|\bdram\b.{0,18}\b(?:aces[oa]|acend\w*|pisc\w*)\b"
NO_DRAM = (r"\b(?:nao (?:acende\w*|vejo|tem|ha)|nenhum\w*)\b.{0,28}\bdram\b"
           r"|\bdram\b.{0,18}\b(?:apag\w*|nao)\b")
SIGNALS = r"\b(?:bipes?|bipando|led de diagnostico|luz de diagnostico)\b"
RESOLVED = r"(?:funcionou|resolveu|resolvi|voltou a funcionar|agora (?:ligou|funcionou|deu video))(?:[.! ]*)"


@dataclass
class Diagnosis:
    stage: str = "triage"
    device: str = ""
    changed_ram: bool = False

    def reply(self):
        if self.stage == "dram":
            if self.device == "notebook":
                return ("A pista de **DRAM** aponta para a etapa de verificação da memória. "
                        "Qual é o modelo do notebook? Com o modelo podemos conferir o significado no manual.")
            change = ("Como você mexeu na RAM, confira no manual os slots recomendados para os módulos. "
                      if self.changed_ram else "")
            return ("A luz **DRAM** que fica acesa aponta para a etapa de verificação da memória. "
                    "O significado exato depende da placa-mãe. "
                    f"{change}Desligue o PC e tire da tomada antes de tocar nas peças. "
                    "Qual é o modelo da placa-mãe e quantos módulos de RAM estão instalados?")
        if self.stage == "no_power":
            check = ("confira se o carregador original ou aprovado para o modelo está conectado"
                     if self.device == "notebook" else
                     "confira o cabo de energia e se a chave externa da fonte, caso exista, está em I")
            return ("Sem luzes, ventoinhas ou som, vamos investigar a **alimentação**. "
                    f"Com o equipamento desligado, {check}. Se for seguro, teste outra tomada. "
                    "Depois disso aparece alguma luz ao tentar ligar?")
        if self.stage == "restart":
            return ("Como ele liga e desliga logo em seguida, vamos observar a **inicialização**. "
                    "Em algum momento aparece imagem, ou ele desliga antes disso? Se houver bipes "
                    "ou um LED de diagnóstico, diga a sequência ou a inscrição ao lado da luz.")
        if self.stage == "boot":
            return ("A tela mostra sinais de inicialização. O próximo passo é descobrir **onde ela para**. "
                    "Você vê o logotipo do fabricante, uma mensagem de erro ou a tela do Windows? "
                    "Se houver uma mensagem, mande o texto exato.")
        if self.stage == "boot_device":
            return ("Esse erro indica que o computador chegou à etapa de procurar o sistema. "
                    "Na BIOS/UEFI, o SSD ou HD onde o sistema está instalado aparece na lista de unidades?")
        if self.stage == "video":
            check = ("Veja se a tela fica totalmente apagada ou mostra o logotipo por um instante."
                     if self.device == "notebook" else
                     "Confira se o monitor está ligado e se a entrada selecionada é a do cabo conectado.")
            followup = ("Como você mexeu na RAM, veja se a luz com a inscrição **DRAM** fica acesa na partida."
                        if self.changed_ram and self.device != "notebook" else
                        "Na partida, aparece algum bipe ou uma luz de diagnóstico que fica acesa?")
            return ("A tela preta direciona a investigação para **falta de vídeo ou falha no autoteste**. "
                    f"{check} {followup}")
        if self.stage == "powered":
            return ("As luzes ou ventoinhas mostram que o aparelho recebe energia. "
                    "Aparece alguma imagem ou logotipo na tela, ou ela fica preta desde o início?")
        if self.stage == "code":
            return ("O bipe ou a luz pode indicar em que etapa a inicialização parou. "
                    "Qual é a sequência de bipes ou a inscrição ao lado da luz? "
                    "Diga também se o indicador só pisca na partida ou fica aceso.")
        return ("Vamos investigar uma pista por vez. **Ao apertar o botão de ligar**, "
                "alguma luz acende, alguma ventoinha gira ou você ouve bipes? "
                "Se ele reage, diga também se aparece imagem ou se desliga logo em seguida.")


def respond(text, case):
    """Retorna o caso atualizado e uma resposta quando a mensagem traz pistas."""
    if re.search(OTHER_TASK, text) or re.search(r"\b(?:celular|smartphone|tablet|console)\b", text):
        return None, None
    if case and re.fullmatch(RESOLVED, text):
        return None, "Que bom que voltou a funcionar. Podemos encerrar essa investigação."

    start = bool(re.search(START, text))
    signs = nlu.matches(text, SIGNS)
    short = text.strip(" .!?")
    is_dram = ((re.search(LED_DRAM, text) or (case and case.stage in {"code", "video"} and short == "dram"))
               and not re.search(NO_DRAM, text))
    boot_error = bool(re.search(BOOT_ERROR, text))
    has_code = bool(re.search(SIGNALS, text) and not re.search(
        r"\b(?:sem|nenhum\w*|nao (?:ouco|ouvi|faz|emite)(?: nenhum\w*)?) bipes?\b", text
    ))
    changed_ram = bool(re.search(RAM_CHANGE, text))
    device = "notebook" if re.search(r"\b(?:notebook|laptop)\b", text) else ""
    if not case and not (start or is_dram or boot_error or any(
        sign in signs for sign in ("video", "boot", "restart")
    )):
        return None, None

    case = case or Diagnosis()
    if device:
        case.device = device
    case.changed_ram = case.changed_ram or changed_ram
    if is_dram:
        case.stage = "dram"
    elif "restart" in signs:
        case.stage = "restart"
    elif boot_error:
        case.stage = "boot_device"
    elif ("no_power" in signs and "powered" not in signs
          or case.stage == "triage" and short in {"nada", "nao", "nenhum"}):
        case.stage = "no_power"
    elif "boot" in signs:
        case.stage = "boot"
    elif has_code:
        case.stage = "code"
    elif "video" in signs or (case.stage == "powered" and short in {"nao", "nenhuma imagem"}):
        if case.stage != "dram":
            case.stage = "video"
    elif "powered" in signs or (case.stage in {"triage", "no_power"} and short == "sim"):
        if case.stage in {"triage", "no_power"}:
            case.stage = "powered"
    elif not (start or changed_ram or device):
        return case, None
    return case, case.reply()
