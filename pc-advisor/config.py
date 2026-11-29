"""Configurações centrais do projeto (caminhos, categorias, features dos modelos)."""
import os
from pathlib import Path

try:  # lê o arquivo .env, se existir
    from dotenv import load_dotenv
    load_dotenv()
except Exception:  # python-dotenv é opcional
    pass

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
TRAIN_DIR = DATA_DIR / "train"
MODELS_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results"
CATALOG_CSV = DATA_DIR / "catalog.csv"
DB_PATH = DATA_DIR / "pcadvisor.db"

SEED = 42

# Ordem em que a busca escolhe as peças (cada uma só depende das anteriores).
CATEGORIES = ["cpu", "motherboard", "ram", "gpu", "case", "psu", "ssd"]

CATEGORY_LABELS = {
    "cpu": "Processador", "motherboard": "Placa-mãe", "ram": "Memória RAM",
    "gpu": "Placa de vídeo", "case": "Gabinete", "psu": "Fonte", "ssd": "SSD",
}

# Tamanho de placa-mãe: o gabinete precisa suportar pelo menos o tamanho da placa.
FORM_RANK = {"matx": 1, "atx": 2}

# Fonte: potência mínima = folga * (TDP da CPU + TDP da GPU + resto do sistema)
PSU_HEADROOM = 1.3
BASE_SYSTEM_W = 100

# Colunas que os modelos de desempenho usam. 'bench_score' é o alvo (nota de benchmark).
FEATURES = {
    "gpu": {
        "num": ["vram_gb", "tdp_w", "boost_clock_mhz", "shaders", "bus_bits", "release_year"],
        "cat": ["vendor"],
        "target": "bench_score",
    },
    "cpu": {
        "num": ["cores", "threads", "base_clock_ghz", "boost_clock_ghz", "l3_mb", "tdp_w"],
        "cat": ["vendor"],
        "target": "bench_score",
    },
}
