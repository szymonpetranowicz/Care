from app.knowledge.catalog import load_catalog
from app.mail_ingest import extract_offers, extract_offers_text, offer_url, source_of
from app.pricing import ReferenceStats
from app.results_ingest import deal_margin

HTML = """
<html><body>
<p>Nowe ogłoszenia dla Twojego wyszukiwania „macbook”</p>
<table><tr><td>
  <a href="https://click.example.com/track?u=https%3A%2F%2Fwww.olx.pl%2Fd%2Foferta%2Fmacbook-air-m1-CID99-IDabc.html%3Futm%3Dmail">
    <img src="https://ireland.apollo.olxcdn.com/v1/files/x/image.jpg" alt="MacBook Air M1 8/256 stan idealny"></a>
  <a href="https://click.example.com/track?u=https%3A%2F%2Fwww.olx.pl%2Fd%2Foferta%2Fmacbook-air-m1-CID99-IDabc.html">MacBook Air M1 8/256 stan idealny</a>
  <div>1 200 zł</div>
</td><td>
  <a href="https://www.olx.pl/d/oferta/macbook-pro-zbity-CID99-IDdef.html">MacBook Pro 13 2017 zbity ekran</a>
  <span>450 zł do negocjacji</span>
</td><td><a href="https://www.olx.pl/mojolx/">Twoje konto</a></td></tr></table>
</body></html>
"""


def test_offer_url_from_tracking_link():
    u = offer_url("https://t.co/r?x=https%253A%252F%252Fwww.olx.pl%252Fd%252Foferta%252Fabc-CID99.html%253Fa%253D1")
    assert u == "https://www.olx.pl/d/oferta/abc-CID99.html"
    assert offer_url("https://www.olx.pl/mojolx/") is None
    assert source_of("https://allegrolokalnie.pl/oferta/x") == "allegro_lokalnie"


def test_extract_offers_from_html_mail():
    items = {i.url: i for i in extract_offers(HTML)}
    assert len(items) == 2
    air = items["https://www.olx.pl/d/oferta/macbook-air-m1-CID99-IDabc.html"]
    assert air.title == "MacBook Air M1 8/256 stan idealny" and air.price_pln == 1200
    assert air.photo.startswith("https://ireland.apollo.olxcdn.com")
    pro = items["https://www.olx.pl/d/oferta/macbook-pro-zbity-CID99-IDdef.html"]
    assert pro.price_pln == 450


def test_extract_offers_from_text_mail():
    text = "MacBook Air M2 uszkodzony\n900 zł\nhttps://www.olx.pl/d/oferta/air-m2-CID99-IDx.html\n"
    items = extract_offers_text(text)
    assert len(items) == 1 and items[0].title == "MacBook Air M2 uszkodzony"


def test_deal_margin_uses_market_or_catalog():
    m1 = load_catalog().by_key("mba_13_m1")  # katalog: 1450–1950
    # bez cen rynkowych: 1450 − 900 − 25 wysyłki
    assert round(deal_margin(m1, 8, 256, 900, None)) == 525
    # z rynkiem 1700–2000
    assert round(deal_margin(m1, 8, 256, 900, ReferenceStats(10, 1700, 2000, True))) == 775
