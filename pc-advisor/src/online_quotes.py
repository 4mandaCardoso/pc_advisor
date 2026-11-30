"""Consulta de anúncios vinculados aos IDs das peças do catálogo."""
import csv
from datetime import datetime
import math
import os
import re
from urllib.parse import urlsplit

import requests

import config

LISTINGS = config.DATA_DIR / "anuncios.csv"
URL = "https://api.mercadolibre.com"
PRICE_ERRORS = {
    401: "O Mercado Livre rejeitou o token. Atualize ML_ACCESS_TOKEN.",
    403: "O Mercado Livre negou acesso ao preço. Confira as permissões da aplicação e do token.",
    404: "Anúncio não encontrado. Confira o ID e se ele continua ativo.",
    410: "Anúncio indisponível. Vincule um anúncio ativo da mesma peça.",
    429: "O Mercado Livre limitou as consultas. Aguarde e tente novamente.",
}


def _listing_map():
    mapping = {}
    with LISTINGS.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file, strict=True)
        if not {"part_id", "item_id"} <= set(rows.fieldnames or []):
            raise ValueError("Use o cabeçalho part_id,item_id em data/anuncios.csv.")
        for row in rows:
            part_id = (row["part_id"] or "").strip()
            item_id = re.fullmatch(r"MLB-?([0-9]+)", (row["item_id"] or "").strip(), re.IGNORECASE)
            if not part_id or not item_id:
                raise ValueError(f"Linha {rows.line_num} de data/anuncios.csv inválida. "
                                 "Informe o código da peça e o ID MLB do anúncio.")
            if part_id in mapping:
                raise ValueError(f"Linha {rows.line_num} de data/anuncios.csv repetida. "
                                 "Vincule apenas um anúncio por peça.")
            mapping[part_id] = f"MLB{item_id[1]}"
    return mapping


def _get_json(http, url, headers, **kwargs):
    response = http.get(url, headers=headers, timeout=4, **kwargs)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Resposta inesperada da API.")
    return data


def _secure_url(value, domain):
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (parsed.scheme == "https" and not parsed.username and not parsed.password
                and (host == domain or host.endswith(f".{domain}"))):
            return value
    except ValueError:
        pass
    return ""


def _photo(item):
    pictures = item.get("pictures")
    if isinstance(pictures, list):
        for picture in pictures:
            if isinstance(picture, dict):
                photo = _secure_url(picture.get("secure_url"), "mlstatic.com")
                if photo:
                    return photo
    return _secure_url(item.get("secure_thumbnail"), "mlstatic.com")


def _quote(part, item_id, http, headers):
    endpoint = f"{URL}/items/{item_id}"
    data = _get_json(http, f"{endpoint}/sale_price", headers, params={"context": "channel_marketplace"})
    raw_amount = data["amount"]
    amount = float(raw_amount)
    if (isinstance(raw_amount, bool) or data.get("currency_id") != "BRL"
            or not math.isfinite(amount) or amount <= 0):
        raise ValueError("Preço inválido.")

    try:
        item = _get_json(http, endpoint, headers)
    except (requests.RequestException, ValueError):
        item = {}
    if item.get("id", item_id) != item_id or item.get("status", "active") != "active":
        return None

    link = (_secure_url(item.get("permalink"), "mercadolivre.com.br")
            or f"https://produto.mercadolivre.com.br/MLB-{item_id[3:]}")
    return {"Imagem": _photo(item), "Peça": part["nome"], "Valor": amount, "Fonte": "Mercado Livre",
            "Consulta": datetime.now().astimezone().strftime("%d/%m/%Y %H:%M"), "Anúncio": link}


def online_quotes(parts, http=requests):
    token = os.getenv("ML_ACCESS_TOKEN", "").strip()
    if not token:
        return [], "Configure ML_ACCESS_TOKEN no arquivo .env para consultar o Mercado Livre."
    try:
        mapping = _listing_map()
    except FileNotFoundError:
        return [], "Vincule os anúncios das peças em data/anuncios.csv."
    except (OSError, UnicodeError, csv.Error):
        return [], "Não foi possível ler data/anuncios.csv. Salve como CSV UTF-8 com vírgulas."
    except ValueError as exc:
        return [], str(exc)

    linked = [(part, mapping[part["id"]]) for part in parts if part["id"] in mapping]
    if not linked:
        return [], "Nenhuma peça desta montagem tem anúncio vinculado em data/anuncios.csv."

    headers = {"Authorization": f"Bearer {token}"}
    quotes, notices = [], []
    for part, item_id in linked:
        try:
            quote = _quote(part, item_id, http, headers)
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            notices.append(PRICE_ERRORS.get(status, "O Mercado Livre não retornou um preço para o anúncio."))
            if status in (401, 429):
                break
        except requests.RequestException:
            notices.append("Falha de conexão com o Mercado Livre. Tente novamente.")
        except (TypeError, ValueError, KeyError, OverflowError):
            notices.append("O Mercado Livre não retornou um preço válido em reais.")
        else:
            if quote is None:
                notices.append("Confira se o ID corresponde a um anúncio ativo da peça.")
            else:
                quotes.append(quote)
    messages = [f"Retorno para {len(quotes)} de {len(parts)} peças. Preços sem frete."] if quotes else []
    return quotes, " ".join([*messages, *dict.fromkeys(notices)])
