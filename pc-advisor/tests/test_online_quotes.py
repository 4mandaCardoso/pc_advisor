import json
from unittest.mock import Mock

import pytest
import requests
from streamlit.testing.v1 import AppTest

from src import chat_ui, online_quotes


PARTS = [{"id": "gpu_rx7600", "nome": "Radeon RX 7600"},
         {"id": "unlinked", "nome": "Outra peça"}]
PRICE = {"amount": 1749.90, "currency_id": "BRL"}
ITEM_URL = "https://api.mercadolibre.com/items/MLB123"
PHOTO = "https://http2.mlstatic.com/photo.jpg"
LINK = "https://produto.mercadolivre.com.br/MLB-123-radeon-rx-7600-_JM"


@pytest.fixture
def listings(tmp_path, monkeypatch):
    path = tmp_path / "anuncios.csv"
    path.write_text("part_id,item_id\ngpu_rx7600,MLB-123\n", encoding="utf-8")
    monkeypatch.setattr(online_quotes, "LISTINGS", path)
    monkeypatch.setenv("ML_ACCESS_TOKEN", "token-de-teste")
    return path


def response(status, payload):
    reply = requests.Response()
    reply.status_code = status
    reply.url = ITEM_URL
    reply._content = json.dumps(payload).encode("utf-8")
    return reply


@pytest.mark.parametrize("photo", [PHOTO, ""])
def test_streamlit_shows_price_listing_and_optional_photo(listings, monkeypatch, photo):
    pictures = [{"secure_url": "https://example.com/fora.jpg"}, {"secure_url": photo}]
    http = Mock()
    http.get.side_effect = [response(200, PRICE),
                            response(200, {"id": "MLB123", "status": "active",
                                           "pictures": pictures, "permalink": LINK})]
    monkeypatch.setattr(chat_ui, "online_quotes",
                        lambda parts: online_quotes.online_quotes(parts, http))
    render_image = Mock(wraps=chat_ui.st.image)
    monkeypatch.setattr(chat_ui.st, "image", render_image)
    app = AppTest.from_string(f"""
from src.chat_ui import _quotes
_quotes({{"pecas": {PARTS!r}}}, "test")
""").run()
    app.button(key="quote_test").click().run()
    assert not app.exception
    assert any("Retorno para 1 de 2 peças" in caption.value for caption in app.caption)
    assert any("R$ 1.749,90" in block.value for block in app.markdown)
    assert app.get("link_button")[0].proto.url == LINK
    if photo:
        render_image.assert_called_once_with(photo, caption="Foto do anúncio")
    else:
        render_image.assert_not_called()
    assert any(caption.value == "Foto indisponível" for caption in app.caption) == (not photo)
    http.get.assert_any_call(f"{ITEM_URL}/sale_price", headers={"Authorization": "Bearer token-de-teste"},
                             timeout=4, params={"context": "channel_marketplace"})


@pytest.mark.parametrize(("status", "notice"), [(401, "rejeitou o token"),
                                               (403, "negou acesso"),
                                               (404, "Anúncio não encontrado")])
def test_reports_price_errors(listings, status, notice):
    http = Mock()
    http.get.return_value = response(status, {})
    quotes, message = online_quotes.online_quotes(PARTS, http)
    assert not quotes
    assert notice in message
    assert "token-de-teste" not in message
    assert http.get.call_count == 1


def test_bad_mapping_fails_before_calling_api(listings):
    listings.write_text("part_id;item_id\ngpu_rx7600;MLB123\n", encoding="utf-8")
    http = Mock()
    quotes, message = online_quotes.online_quotes(PARTS, http)
    assert not quotes
    assert "cabeçalho" in message
    http.get.assert_not_called()


def test_price_remains_when_listing_details_fail(listings):
    http = Mock()
    http.get.side_effect = [response(200, PRICE), requests.Timeout()]
    quotes, _ = online_quotes.online_quotes(PARTS, http)
    assert quotes[0]["Valor"] == PRICE["amount"]
    assert quotes[0]["Imagem"] == ""
    assert quotes[0]["Anúncio"] == "https://produto.mercadolivre.com.br/MLB-123"
