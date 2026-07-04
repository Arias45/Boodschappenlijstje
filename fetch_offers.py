#!/usr/bin/env python3
"""
Haalt actuele aanbiedingen op bij AH en Jumbo via hun (onofficiële) mobiele API's
en schrijft ze naar offers.json in de root van de repo.

LET OP: dit zijn geen officiële API's. Endpoints kunnen wijzigen.
Referentie-implementaties: zoek op GitHub naar "supermarket-connector",
"albert-heijn-wrapper" of "python-ah" voor actuele endpoint-details.

Draait in GitHub Actions (zie .github/workflows/update-offers.yml).
"""

import json
import re
import sys
import datetime
import urllib.request

OUT = "offers.json"
UA = "Appie/8.60.1 (Android; 13)"


def http_json(url, headers=None, data=None, method=None):
    req = urllib.request.Request(url, method=method)
    req.add_header("User-Agent", UA)
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    body = json.dumps(data).encode() if data is not None else None
    with urllib.request.urlopen(req, body, timeout=30) as r:
        return json.loads(r.read().decode())


def parse_mechanism(text):
    """Zet actietekst om in een machine-leesbaar mechanisme."""
    t = (text or "").lower()
    m = re.search(r"(\d+)\s*\+\s*(\d+)\s*gratis", t)
    if m:
        return {"type": "x_plus_y", "buy": int(m.group(1)), "free": int(m.group(2))}
    if "2e halve prijs" in t or "tweede halve prijs" in t:
        return {"type": "second_half"}
    m = re.search(r"(\d+)\s*%\s*korting", t)
    if m:
        return {"type": "percent", "value": int(m.group(1)) / 100}
    m = re.search(r"(\d+)\s*voor\s*(?:€\s*)?(\d+[.,]\d{2})", t)
    if m:
        return {"type": "multi_price", "count": int(m.group(1)),
                "price": float(m.group(2).replace(",", "."))}
    return {"type": "unknown"}


def fetch_ah():
    """AH bonus via anonieme token op de mobiele API."""
    offers = []
    try:
        tok = http_json(
            "https://api.ah.nl/mobile-auth/v1/auth/token/anonymous",
            data={"clientId": "appie"},
        )
        headers = {"Authorization": f"Bearer {tok['access_token']}"}
        # Bonus-overzicht; structuur kan wijzigen — pas paden aan indien nodig.
        data = http_json(
            "https://api.ah.nl/mobile-services/bonuspage/v1/metadata",
            headers=headers,
        )
        periods = data.get("periods") or []
        for period in periods:
            for section in period.get("urlMetadataList", []):
                url = section.get("url")
                if not url:
                    continue
                seg = http_json(
                    f"https://api.ah.nl/mobile-services/{url.lstrip('/')}",
                    headers=headers,
                )
                for group in seg.get("bonusGroupOrProducts", []):
                    bg = group.get("bonusGroup") or {}
                    title = bg.get("title") or ""
                    deal = bg.get("bonusMechanism") or ""
                    price = bg.get("bonusPrice")
                    if title:
                        offers.append({
                            "store": "ah",
                            "title": title,
                            "deal_text": deal,
                            "mechanism": parse_mechanism(deal),
                            "price": price,
                            "valid_until": bg.get("bonusEndDate"),
                        })
    except Exception as e:
        print(f"[AH] mislukt: {e}", file=sys.stderr)
    print(f"[AH] {len(offers)} aanbiedingen")
    return offers


def fetch_jumbo():
    """Jumbo promoties via de mobiele API (geen auth nodig)."""
    offers = []
    try:
        data = http_json(
            "https://mobileapi.jumbo.com/v17/promotion-overview?store_id=",
        )
        for tab in data.get("tabs", []):
            for prom in tab.get("promotions", []) or []:
                title = prom.get("title") or ""
                tags = prom.get("tags") or []
                deal = " ".join(t.get("text", "") for t in tags)
                if title:
                    offers.append({
                        "store": "jumbo",
                        "title": title,
                        "deal_text": deal,
                        "mechanism": parse_mechanism(deal),
                        "price": None,
                        "valid_until": prom.get("endDate"),
                    })
    except Exception as e:
        print(f"[Jumbo] mislukt: {e}", file=sys.stderr)
    print(f"[Jumbo] {len(offers)} aanbiedingen")
    return offers


def main():
    offers = fetch_ah() + fetch_jumbo()
    result = {
        "updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "count": len(offers),
        "offers": offers,
    }
    # Schrijf ook bij 0 resultaten weg, zodat je in de app ziet wanneer
    # de scraper voor het laatst draaide (en of hij stuk is).
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(f"{OUT} geschreven: {len(offers)} aanbiedingen")


if __name__ == "__main__":
    main()
