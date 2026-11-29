"""Classificador local e regras de extração para o chat."""
import csv
from functools import lru_cache
import re
import unicodedata

import config

DATASET = config.TRAIN_DIR / "intencoes.csv"
INTENTS = {"montar", "comparar", "buscar", "ajustar", "ajuda", "outro"}

PROFILES = {
    "gaming": r"jog\w*|gam(?:er|ing|es?)|esports",
    "video": r"video(?:s)?|edicao|premiere|davinci",
    "programacao": r"program\w*|estud\w*|escritorio|uso geral|codar|desenvolvimento",
    "ia_local": r"ia|machine learning|inteligencia artificial|llms?",
}
CATEGORIES = {
    "gpu": r"gpus?|placas? de video",
    "cpu": r"cpus?|processador(?:es)?",
    "motherboard": r"placas?[ -]mae",
    "ram": r"ram|memorias?(?: ram)?",
    "case": r"gabinetes?",
    "psu": r"fontes?",
    "ssd": r"ssds?|armazenamento",
}
FEEDBACK = {
    "mais_vram": r"mais vram|mais memoria de video",
    "mais_gpu": r"mais (?:gpu|placa de video)|(?:gpu|placa de video) mais (?:forte|potente)",
    "mais_cpu": r"mais (?:cpu|processador)|(?:cpu|processador) mais (?:forte|potente)",
    "mais_ram": r"mais (?:ram|memoria(?: ram)?)",
    "mais_armazenamento": r"mais (?:ssd|armazenamento|espaco)",
    "mais_barato": r"ficou caro|mais barat[oa]|reduzir (?:o )?custo",
    "mais_potente": r"mais potente|mais desempenho",
}
_AMOUNT = r"(?<![\w.,-])(?P<sign>-\s*)?(?P<money>r\$\s*)?(?P<inner_sign>-\s*)?(?P<number>\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[,.]\d{1,2})?)(?:\s*(?P<unit>mil\b|reais?\b|k\b))?(?!\w|[.,]\d)"
_MONEY_CONTEXT = r"(?:ate|tenho|(?:meu )?orcamento(?: de| e)?|limite(?: de)?|(?:posso )?gastar(?: ate)?|por)\s*[:=]?\s*$"
_CONSUMER_ITEM = r"\b(?:notebooks?|laptops?|celulares?|smartphones?|tablets?|consoles?|monitores?)\b"


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def matches(text, patterns):
    return [key for key, pattern in patterns.items() if re.search(rf"\b(?:{pattern})\b", text)]


def amounts(text):
    values = []
    for match in re.finditer(_AMOUNT, text):
        prefix = text[:match.start()]
        suffix = text[match.end():]
        if not (match["money"] or match["unit"] or re.search(_MONEY_CONTEXT, prefix)
                or (not prefix.strip() and not suffix.strip(" .!?"))):
            continue
        if not match["money"] and not match["unit"] and re.match(r"\s*(?:gb|tb|hz|fps|w|p)\b", suffix):
            continue
        raw = match["number"]
        if "," in raw or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
            raw = raw.replace(".", "").replace(",", ".")
        value = float(raw) * (1000 if match["unit"] in {"mil", "k"} else 1)
        values.append(-value if match["sign"] or match["inner_sign"] else value)
    return list(dict.fromkeys(values))


def examples(path=DATASET):
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    labels = [row["intencao"].strip() for row in rows]
    phrases = [normalize(row["frase"].strip()) for row in rows]
    if set(labels) != INTENTS or min(labels.count(k) for k in INTENTS) < 2 or not all(phrases):
        raise ValueError("O CSV precisa de ao menos duas frases para cada intenção conhecida.")
    if len(set(phrases)) != len(phrases):
        raise ValueError("Remova frases repetidas do CSV de intenções.")
    return phrases, labels


def new_model():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import make_pipeline
    from sklearn.svm import LinearSVC

    return make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5)),
                         LinearSVC(random_state=config.SEED))


@lru_cache(maxsize=1)
def model():
    phrases, labels = examples()
    return new_model().fit(phrases, labels)


def out_of_scope(text):
    return bool(re.search(_CONSUMER_ITEM, text))


def interpret(message):
    text = normalize(message).strip()
    score = model().decision_function([text])[0]
    best = score.argsort()[-2:][::-1]
    if score[best[0]] - score[best[1]] < 0.12:
        return "indefinido"
    return model().classes_[best[0]]


def main():
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.metrics import classification_report

    phrases, labels = examples()
    folds = StratifiedKFold(n_splits=min(5, min(labels.count(k) for k in INTENTS)),
                            shuffle=True, random_state=config.SEED)
    predicted = cross_val_predict(new_model(), phrases, labels, cv=folds)
    print(classification_report(labels, predicted, zero_division=0))
    model()
    print(f"Classificador local treinado com {len(phrases)} frases.")
    print("O aplicativo treina novamente, a partir do CSV, no primeiro uso de cada processo.")


if __name__ == "__main__":
    main()

