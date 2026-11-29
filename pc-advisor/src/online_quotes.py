"""Consulta de anúncios vinculados aos IDs das peças do catálogo."""
import csv
import math
import os
import re
from urllib.parse import urlsplit
from datetime import datetime

import requests

import config

LISTINGS = config.DATA_DIR / "anuncios.csv"
URL = "https://api.mercadolibre.com"


def online_quotes(parts, http=requests):
    token = os.getenv("ML_ACCESS_TOKEN")
    if not token:
        return [], "Configure ML_ACCESS_TOKEN para consultar o Mercado Livre."
    if not LISTINGS.is_file():
        return [], "Adicione os anúncios correspondentes em data/anuncios.csv."
    with LISTINGS.open(encoding="utf-8-sig", newline="") as file:
        mapping = {r["part_id"].strip(): r["item_id"].strip() for r in csv.DictReader(file)}
    quotes = []
    for part in parts:
        item_id = mapping.get(part["id"], "")
        if not re.fullmatch(r"MLB[0-9]+", item_id):
            continue
        try:
            response = http.get(f"{URL}/items/{item_id}/sale_price",
                                headers={"Authorization": f"Bearer {token}"}, timeout=4)
            response.raise_for_status()
            data = response.json()
            amount = float(data["amount"])
            if data.get("currency_id") != "BRL" or not math.isfinite(amount) or amount <= 0:
                continue
        except (requests.RequestException, TypeError, ValueError, KeyError):
            continue
        photo = ""
        try:
            product = http.get(f"{URL}/items/{item_id}",
                               headers={"Authorization": f"Bearer {token}"}, timeout=4)
            product.raise_for_status()
            item = product.json()
            pictures = item.get("pictures") or []
            candidate = (pictures[0].get("secure_url") if pictures else None) or item.get("secure_thumbnail", "")
            parsed = urlsplit(candidate)
            if parsed.scheme == "https" and (parsed.hostname or "").endswith(".mlstatic.com"):
                photo = candidate
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
            pass
        quotes.append({"Imagem": photo, "Peça": part["nome"], "Valor": amount, "Fonte": "Mercado Livre",
                       "Consulta": datetime.now().astimezone().strftime("%d/%m/%Y %H:%M"),
                       "Anúncio": f"https://produto.mercadolivre.com.br/MLB-{item_id[3:]}"})
    message = ("Valores dos anúncios consultados, sem frete. "
               f"Retorno para {len(quotes)} de {len(parts)} peças."
               if quotes else "Nenhum anúncio retornou valor. Confira os IDs, o token e a conexão.")
    return quotes, message
