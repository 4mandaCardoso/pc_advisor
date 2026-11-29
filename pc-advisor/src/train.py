"""Atalho: python -m src.train gpu cpu   (treina e avalia os modelos de desempenho)."""
from src.perf_model import train

if __name__ == "__main__":
    import sys
    kinds = sys.argv[1:] or ["gpu", "cpu"]
    for k in kinds:
        print(f"== Treinando modelo de {k.upper()} ==")
        train(k)
