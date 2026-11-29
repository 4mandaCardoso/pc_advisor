"""Aprendizado das preferências do usuário durante a conversa (aprendizado online).

Cada feedback ("quero mais placa de vídeo", "ficou caro") ajusta os pesos do perfil com uma
atualização multiplicativa (estilo Hedge / gradiente exponenciado):
        w_k  <-  w_k * (1 + lr)      para o componente k que o usuário quer reforçar
e depois os pesos são renormalizados para somar 1. Assim o agente aprende, a cada rodada,
o que ESTE usuário valoriza, sem precisar de dados de outras pessoas.
"""
from src.profiles import get_profile

FEEDBACK_KINDS = ["mais_gpu", "mais_cpu", "mais_ram", "mais_armazenamento",
                  "mais_vram", "mais_barato", "mais_potente"]

_TARGET = {
    "mais_gpu": ["gpu"], "mais_cpu": ["cpu"], "mais_ram": ["ram"],
    "mais_armazenamento": ["ssd"], "mais_vram": ["vram"],
}


class UserPrefs:
    def __init__(self, profile_name: str, lr: float = 0.5, min_weight: float = 0.02):
        self.profile_name = profile_name
        self.lr = lr
        self.min_weight = min_weight
        self.weights = dict(get_profile(profile_name)["weights"])
        self.price_sensitivity = 0.0
        self.history = []

    def reset_profile(self, profile_name: str):
        self.__init__(profile_name, self.lr, self.min_weight)

    def update(self, kind: str):
        if kind not in FEEDBACK_KINDS:
            raise ValueError(f"Feedback desconhecido: {kind}. Opções: {FEEDBACK_KINDS}")
        if kind == "mais_barato":
            self.price_sensitivity = min(1.0, self.price_sensitivity + 0.25)
        elif kind == "mais_potente":
            self.price_sensitivity = max(0.0, self.price_sensitivity - 0.25)
        else:
            for k in _TARGET[kind]:
                self.weights[k] = max(self.weights[k], self.min_weight) * (1.0 + self.lr)
            total = sum(self.weights.values())
            self.weights = {k: v / total for k, v in self.weights.items()}
        self.history.append(kind)

    def as_dict(self):
        return {"perfil": self.profile_name,
                "pesos": {k: round(v, 3) for k, v in self.weights.items()},
                "sensibilidade_preco": self.price_sensitivity,
                "feedbacks": list(self.history)}
