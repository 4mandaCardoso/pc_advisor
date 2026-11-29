"""Perfis de uso: quanto cada componente importa para cada tipo de uso.

Os pesos de cada perfil somam 1. 'targets' diz a partir de quanto a RAM, a VRAM e o SSD
deixam de agregar valor (acima do alvo, o ganho é zero). 'balance_alpha' controla a
penalidade de gargalo (CPU e GPU muito desbalanceadas desperdiçam potência).
"""

PROFILES = {
    "gaming": {
        "label": "Jogos",
        "weights": {"cpu": 0.22, "gpu": 0.50, "vram": 0.10, "ram": 0.10, "ssd": 0.08},
        "balance_alpha": 0.35,
        "targets": {"vram_gb": 12, "ram_gb": 16, "ssd_gb": 1000},
    },
    "video": {
        "label": "Edição de vídeo",
        "weights": {"cpu": 0.35, "gpu": 0.20, "vram": 0.05, "ram": 0.22, "ssd": 0.18},
        "balance_alpha": 0.15,
        "targets": {"vram_gb": 8, "ram_gb": 32, "ssd_gb": 1000},
    },
    "programacao": {
        "label": "Programação e uso geral",
        "weights": {"cpu": 0.42, "gpu": 0.03, "vram": 0.00, "ram": 0.30, "ssd": 0.25},
        "balance_alpha": 0.0,
        "targets": {"vram_gb": 4, "ram_gb": 32, "ssd_gb": 1000},
    },
    "ia_local": {
        "label": "IA / Machine Learning local",
        "weights": {"cpu": 0.10, "gpu": 0.30, "vram": 0.40, "ram": 0.12, "ssd": 0.08},
        "balance_alpha": 0.10,
        "targets": {"vram_gb": 16, "ram_gb": 32, "ssd_gb": 1000},
    },
}


def get_profile(name: str) -> dict:
    if name not in PROFILES:
        raise ValueError(f"Perfil desconhecido: {name!r}. Opções: {list(PROFILES)}")
    return PROFILES[name]
