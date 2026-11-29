"""Coleta de preços por API (Mercado Livre) + importação manual por CSV.

IMPORTANTE (leia antes de usar):
  * Este código segue a documentação pública do Mercado Livre (OAuth 2.0 + /sites/MLB/search),
    mas APIs mudam. Confira a documentação atual em https://developers.mercadolivre.com.br
    (seções "Autenticação" e "Consultas avançadas / busca") e ajuste se algum campo mudar.
  * Anúncios têm lixo (usados, kits, acessórios, golpes). Por isso o preço de cada peça é
    uma ESTIMATIVA robusta (mediana dos anúncios novos mais baratos, depois de filtrar por
    palavras obrigatórias e remover outliers). Sempre confira alguns preços à mão.
  * Respeite os termos de uso e os limites de requisição da API.
"""
import os
import re
import statistics
import time

import pandas as pd
import requests

from src import db

BASE_URL = "https://api.mercadolibre.com"
SITE = "MLB"  # Brasil

# Palavras que indicam que o anúncio NÃO é a peça em si.
DEFAULT_EXCLUDE = (r"\b(usad[oa]s?|defeito|sucata|notebook|laptop|suporte|adaptador|cabos?|capa|"
                   r"adesivo|chaveiro|miniatura|r[eé]plica|etiqueta)\b|retirada de pe|"
                   r"para pe[cç]as|caixa vazia")


class MercadoLivreClient:
    def __init__(self, client_id=None, client_secret=None, access_token=None,
                 session=None, sleep=0.4):
        self.client_id = client_id or os.getenv("ML_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("ML_CLIENT_SECRET")
        self.token = access_token or os.getenv("ML_ACCESS_TOKEN") or None
        self.http = session or requests.Session()
        self.sleep = sleep

    def authenticate(self):
        """Obtém um token de aplicação (client_credentials). Confira na documentação se o
        seu tipo de aplicação usa este fluxo."""
        if not (self.client_id and self.client_secret):
            raise RuntimeError("Defina ML_CLIENT_ID e ML_CLIENT_SECRET (ou ML_ACCESS_TOKEN) no .env")
        r = self.http.post(
            f"{BASE_URL}/oauth/token",
            headers={"accept": "application/json",
                     "content-type": "application/x-www-form-urlencoded"},
            data={"grant_type": "client_credentials", "client_id": self.client_id,
                  "client_secret": self.client_secret},
            timeout=20)
        r.raise_for_status()
        self.token = r.json()["access_token"]
        return self.token

    def search(self, query: str, limit: int = 50) -> list:
        if not self.token:
            self.authenticate()
        r = self.http.get(f"{BASE_URL}/sites/{SITE}/search",
                          params={"q": query, "limit": limit},
                          headers={"Authorization": f"Bearer {self.token}"}, timeout=20)
        r.raise_for_status()
        time.sleep(self.sleep)  # gentileza com o servidor
        return r.json().get("results", [])


def estimate_price(results, must_include=(), exclude_regex="", k=5, min_matches=3):
    """Estima o preço de uma peça a partir de anúncios. Retorna (preço, url, n) ou None."""
    must = [m.strip().lower() for m in must_include if m.strip()]
    excl = re.compile("|".join(x for x in (DEFAULT_EXCLUDE, exclude_regex) if x), re.I)
    ok = []
    for it in results:
        title = str(it.get("title", "")).lower()
        price = it.get("price")
        if not price or price <= 0:
            continue
        if it.get("currency_id", "BRL") != "BRL":
            continue
        if it.get("condition", "new") != "new":
            continue
        if not all(m in title for m in must):
            continue
        if excl.search(title):
            continue
        ok.append((float(price), it.get("permalink", "")))
    if len(ok) < min_matches:
        return None
    ok.sort()
    med_all = statistics.median(p for p, _ in ok)
    ok = [x for x in ok if x[0] >= 0.6 * med_all]       # tira preços suspeitos de tão baixos
    chosen = ok[:k]
    if len(chosen) < min_matches:
        return None
    price = statistics.median(p for p, _ in chosen)
    return price, chosen[0][1], len(chosen)


def update_prices_from_api(specs: pd.DataFrame, client, con, only_ids=None, verbose=True):
    """Para cada peça do catálogo com 'search_query', busca anúncios e grava o preço no banco."""
    report = {"atualizadas": [], "falharam": []}
    for _, row in specs.iterrows():
        if only_ids and row["id"] not in only_ids:
            continue
        if not str(row.get("search_query", "")).strip():
            continue
        try:
            res = client.search(row["search_query"])
            est = estimate_price(res, str(row.get("must_include", "")).split("|"),
                                 str(row.get("exclude_regex", "")))
        except Exception as e:  # rede, token, limite de requisições...
            report["falharam"].append((row["id"], f"erro: {e}"))
            if verbose:
                print(f"  [falhou] {row['id']}: {e}")
            continue
        if est is None:
            report["falharam"].append((row["id"], "poucos anúncios válidos"))
            if verbose:
                print(f"  [sem preço] {row['id']}: poucos anúncios válidos (refine search_query)")
            continue
        price, url, n = est
        db.save_price(con, row["id"], price, "mercadolivre", url, n)
        report["atualizadas"].append((row["id"], price))
        if verbose:
            print(f"  [ok] {row['id']}: R$ {price:,.2f} ({n} anúncios)")
    return report


def import_prices_csv(path, con):
    """Importa preços manuais: CSV com colunas id,price_brl (e opcional source)."""
    df = pd.read_csv(path)
    n = 0
    for _, r in df.iterrows():
        db.save_price(con, str(r["id"]), float(r["price_brl"]), str(r.get("source", "manual")))
        n += 1
    return n


def main():
    import argparse
    from src import catalog as cat_mod
    ap = argparse.ArgumentParser(description="Atualiza os preços do catálogo.")
    ap.add_argument("--from-csv", help="CSV manual com colunas id,price_brl[,source]")
    ap.add_argument("--only", nargs="*", help="atualizar só estes ids")
    args = ap.parse_args()
    con = db.connect()
    if args.from_csv:
        print(f"{import_prices_csv(args.from_csv, con)} preços importados.")
        return
    specs = cat_mod.load_specs()
    client = MercadoLivreClient()
    rep = update_prices_from_api(specs, client, con, only_ids=set(args.only or []))
    print(f"\nAtualizadas: {len(rep['atualizadas'])} | Falharam: {len(rep['falharam'])}")


if __name__ == "__main__":
    main()
