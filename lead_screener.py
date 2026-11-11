#!/usr/bin/env python3
"""
lead_screener.py  (v1)

Pre-screens e-commerce stores for the "AI customer support for Shopify brands"
offer. Give it a list of store domains; it checks a few PUBLIC pages per store
(homepage, contact page, about page, /products.json) and writes a ranked CSV
you can open in Google Sheets or Excel.

What it checks
  - Is it a Shopify store?
  - Does it already use a helpdesk / chat tool, or an AI-native support vendor?
  - Does it look US-based? (address, phone format, USD storefront, mentions)
  - Public contact emails (generic support inboxes vs. named addresses)
  - Founder / owner name hints from the About page (UNVERIFIED hints)
  - Maturity signals (Klaviyo, Yotpo, Meta Pixel, ...) and catalog size
  - Ready-made links: Trustpilot page, Meta Ad Library search, LinkedIn search

What it does NOT do
  - It does not send email, log in anywhere, or scrape Trustpilot/LinkedIn/Meta.
  - It cannot verify revenue or find verified personal emails.
  - Detection is heuristic. Review every row before you email anyone.

Usage
  pip install requests
  python lead_screener.py domains.txt -o leads.csv
  python lead_screener.py domains.txt -o leads.csv --workers 4 --hide-fail

Input file: one domain or URL per line. Blank lines and lines starting with #
are ignored. A CSV whose first column is the domain also works.
"""

from __future__ import annotations

import argparse
import csv
import html as htmllib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote_plus, urljoin, urlparse

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("Missing dependency. Run:  pip install requests")

# --------------------------------------------------------------------------
# Config you may want to edit
# --------------------------------------------------------------------------

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Substrings (lowercase) searched in the homepage HTML.
SUPPORT_TOOLS = {
    "Gorgias": ["gorgias.chat", "config.gorgias", "gorgias.io"],
    "Zendesk": ["zdassets.com", "zendesk.com", "zopim"],
    "Intercom": ["widget.intercom.io", "intercomsettings", "intercomcdn.com"],
    "Tidio": ["code.tidio.co", "tidiochatapi", "tidio-chat"],
    "Re:amaze": ["cdn.reamaze.com", "reamaze"],
    "Help Scout": ["beacon-v2.helpscout.net", "helpscout.net"],
    "Freshdesk/Freshchat": ["wchat.freshchat.com", "freshchat", "freshdesk.com"],
    "Gladly": ["cdn.gladly.com", "gladly.com"],
    "Kustomer": ["kustomer.com", "kustomerapp"],
    "LiveChat": ["cdn.livechatinc.com", "livechatinc.com"],
    "Drift": ["js.driftt.com"],
    "Crisp": ["client.crisp.chat", "crisp.chat"],
    "Shopify Inbox": ["shopify-chat", "shopifychat"],
    # AI-native support vendors (treated as "already has AI" -> FAIL)
    "Siena": ["siena.cx", "siena.ai"],
    "Richpanel": ["richpanel"],
    "Ada": ["static.ada.support", "ada.cx"],
    "Decagon": ["decagon.ai"],
    "Forethought": ["forethought.ai"],
    "Zowie": ["zowie.ai"],
}
AI_NATIVE = {"Siena", "Richpanel", "Ada", "Decagon", "Forethought", "Zowie"}

# Signals that the store is a real, funded brand.
STACK_SIGNALS = {
    "Klaviyo": ["klaviyo.com"],
    "Yotpo": ["yotpo.com"],
    "Okendo": ["okendo.io"],
    "Judge.me": ["judge.me", "judgeme"],
    "Stamped": ["stamped.io"],
    "Loox": ["loox.io"],
    "Recharge": ["rechargepayments", "rechargecdn"],
    "Postscript": ["postscript.io"],
    "Attentive": ["attn.tv", "attentivemobile"],
    "Meta Pixel": ["connect.facebook.net/en_us/fbevents"],
    "TikTok Pixel": ["analytics.tiktok.com"],
}

SHOPIFY_HTML_MARKERS = [
    "cdn.shopify.com", "shopify.theme", "myshopify.com",
    "shopify-checkout", "window.shopify", "shopify.shop =",
]
SHOPIFY_HEADERS = ["x-shopid", "x-shardid", "x-shopify-stage"]

PASS_MIN_SCORE = 5

COLUMNS = [
    "domain", "brand", "verdict", "score", "notes",
    "shopify", "us_signal", "support_tools", "ai_risk",
    "generic_emails", "named_emails", "name_hints",
    "contact_page", "about_page", "products_count", "stack_signals",
    "trustpilot_url", "meta_ads_url", "linkedin_search_url",
    # Fill these in by hand as you work through the list:
    "evidence_quote", "pain_note", "contact_name", "contact_email",
    "status", "last_emailed",
]

# --------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------

US_STATES = (
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS "
    "MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV "
    "WI WY DC"
).split()
ADDR_RE = re.compile(
    r"[A-Za-z .'\-]{2,40},?\s+(?:" + "|".join(US_STATES) + r")\.?\s+\d{5}(?:-\d{4})?\b"
)
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.\-]?)?\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}(?!\d)")
NON_US_RE = re.compile(
    r"\b(United Kingdom|UK|Australia|Canada|Germany|Ireland|France|Netherlands|"
    r"Lithuania|India|China|Hong Kong|Singapore|New Zealand|Sweden|Denmark)\b"
)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
BAD_EMAIL_END = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js")
BAD_EMAIL_DOMAINS = ("sentry", "shopify", "example.", "wixpress", "domain.com")
GENERIC_LOCALS = {
    "support", "hello", "info", "contact", "help", "care", "orders", "order",
    "team", "customerservice", "customercare", "service", "sales", "shop",
    "admin", "hi", "cs", "returns", "press", "wholesale", "hey", "mail", "office",
}

NAME = r"[A-Z][a-z]{1,15}(?:\s+[A-Z][a-z]{1,15}){1,2}"
NAME_P1 = re.compile(
    r"(?i:founded by|co-?founders?|founder|ceo|owner)"
    r"(?:\s*(?i:and|&)\s*(?i:ceo|founder))?\s*[,:|\-\u2013\u2014]?\s*(" + NAME + r")"
)
NAME_P2 = re.compile(
    r"(" + NAME + r")\s*[,|\-\u2013\u2014]\s*(?i:co-?founder|founder|ceo|owner)"
)
NAME_STOP = {
    "Our", "The", "Meet", "Note", "Letter", "From", "About", "Story", "Welcome",
    "Hi", "Hello", "Founder", "Co", "Ceo", "Team", "Contact", "Shop", "Brand",
    "Read", "More", "Learn", "Mission", "Behind", "Us", "We", "Why", "How",
    "Who", "Home", "Page", "Menu", "Cart", "Login", "Search",
}


def strip_tags(html_text: str, sep: str = " ") -> str:
    t = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html_text)
    t = re.sub(r"(?s)<!--.*?-->", " ", t)
    t = re.sub(r"<[^>]+>", sep, t)
    t = htmllib.unescape(t)
    if sep.strip():
        t = re.sub(r"(?:\s*" + re.escape(sep.strip()) + r"\s*){2,}", f" {sep.strip()} ", t)
    return re.sub(r"\s+", " ", t)


def extract_emails(*html_blobs: str) -> list[str]:
    found: list[str] = []
    for blob in html_blobs:
        for m in EMAIL_RE.findall(htmllib.unescape(blob)):
            e = m.lower().strip(".")
            if e.endswith(BAD_EMAIL_END):
                continue
            dom = e.split("@", 1)[1]
            if any(b in dom for b in BAD_EMAIL_DOMAINS):
                continue
            if e not in found:
                found.append(e)
    return found


def extract_names(text_with_seps: str, limit: int = 3) -> list[str]:
    names: list[str] = []
    for pat in (NAME_P1, NAME_P2):
        for m in pat.finditer(text_with_seps):
            cand = m.group(1).strip()
            if any(tok in NAME_STOP for tok in cand.split()):
                continue
            if cand not in names:
                names.append(cand)
    return names[:limit]


def guess_brand(html_text: str, domain: str) -> str:
    for pat in (
        r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:site_name["\']',
    ):
        m = re.search(pat, html_text, re.I)
        if m:
            return htmllib.unescape(m.group(1)).strip()
    m = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.I | re.S)
    if m:
        t = htmllib.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
        t = re.split(r"\s[|\u2013\u2014\-]\s", t)[0].strip()
        if t:
            return t
    return domain.split(".")[0].title()


# --------------------------------------------------------------------------
# Networking
# --------------------------------------------------------------------------

def http_get(session: requests.Session, url: str, timeout: float, delay: float = 0.0):
    if delay:
        time.sleep(delay)
    try:
        return session.get(url, timeout=(min(timeout, 5.0), timeout), allow_redirects=True), None
    except requests.RequestException as exc:
        return None, type(exc).__name__


def same_site(a: str, b: str) -> bool:
    strip = lambda h: h.split(":")[0].lower().removeprefix("www.")  # noqa: E731
    return strip(a) == strip(b)


def find_links(html_text: str, base: str, keywords: list[str]) -> list[str]:
    out: list[str] = []
    host = urlparse(base).netloc
    for m in re.finditer(r'href=["\']([^"\'#?]+)', html_text, re.I):
        href = m.group(1).strip()
        low = href.lower()
        if "/products/" in low or "/collections/" in low:
            continue
        if low.endswith((".jpg", ".png", ".webp", ".pdf", ".svg", ".css", ".js")):
            continue
        if not any(k in low for k in keywords):
            continue
        url = urljoin(base + "/", href)
        if same_site(urlparse(url).netloc, host) and url not in out:
            out.append(url)
    return out


def first_ok_page(session, urls: list[str], timeout: float, delay: float):
    seen = set()
    for url in urls[:4]:
        if url in seen:
            continue
        seen.add(url)
        r, _ = http_get(session, url, timeout, delay)
        if r is not None and r.status_code == 200 and len(r.text) > 500:
            return url, r.text
    return "", ""


# --------------------------------------------------------------------------
# Per-store screening
# --------------------------------------------------------------------------

def parse_entry(raw: str):
    raw = raw.strip().strip('"')
    if not raw or raw.startswith("#"):
        return None
    if "," in raw and not raw.lower().startswith("http"):
        raw = raw.split(",")[0].strip().strip('"')
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    p = urlparse(raw)
    host = p.netloc.lower()
    bare = host.split(":")[0].removeprefix("www.")
    if not bare or ("." not in bare and bare not in {"localhost", "127.0.0.1"}):
        return None
    return f"{p.scheme}://{host}", bare


def helper_links(domain: str, brand: str) -> dict:
    return {
        "trustpilot_url": f"https://www.trustpilot.com/review/{domain}",
        "meta_ads_url": (
            "https://www.facebook.com/ads/library/?active_status=active&ad_type=all"
            f"&country=US&q={quote_plus(brand)}&search_type=keyword_unordered"
        ),
        "linkedin_search_url": (
            "https://www.linkedin.com/search/results/people/?keywords="
            + quote_plus(f"{brand} founder")
        ),
    }


def screen_store(base: str, domain: str, timeout: float, delay: float) -> dict:
    row = {c: "" for c in COLUMNS}
    row["domain"] = domain
    row["brand"] = domain.split(".")[0].title()
    row.update(helper_links(domain, row["brand"]))

    session = requests.Session()
    session.headers.update({
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json",
        "Accept-Language": "en-US,en;q=0.9",
    })

    resp, err = http_get(session, base + "/", timeout)
    if resp is None or resp.status_code >= 400:
        row.update(verdict="FAIL", score=0,
                   notes=f"unreachable ({err or resp.status_code})")
        return row

    home = resp.text
    home_low = home.lower()
    parsed = urlparse(resp.url)
    site = f"{parsed.scheme}://{parsed.netloc}"
    headers = {k.lower(): v for k, v in resp.headers.items()}

    row["brand"] = guess_brand(home, domain)
    row.update(helper_links(domain, row["brand"]))

    # --- Shopify & E-commerce Platforms ----------------------------------
    shopify = any(m in home_low for m in SHOPIFY_HTML_MARKERS) or any(
        h in headers for h in SHOPIFY_HEADERS
    )
    products_count = ""
    pj, _ = http_get(session, site + "/products.json?limit=250", timeout, delay)
    if pj is not None and pj.status_code == 200:
        try:
            data = pj.json()
            if isinstance(data, dict) and isinstance(data.get("products"), list):
                shopify = True
                products_count = len(data["products"])
        except (ValueError, json.JSONDecodeError):
            pass

    # Detect other e-commerce platforms if not Shopify
    platform = "Shopify" if shopify else ""
    if not platform:
        if "woocommerce" in home_low or ("wp-content" in home_low and "cart" in home_low):
            platform = "WooCommerce"
        elif "bigcommerce" in home_low or "cdn11.bigcommerce.com" in home_low:
            platform = "BigCommerce"
        elif "magento" in home_low or "mage/" in home_low:
            platform = "Magento"
        elif "squarespace" in home_low and ("cart" in home_low or "shop" in home_low):
            platform = "Squarespace"
        elif any(k in home_low for k in ["/cart", "add to cart", "checkout", "shopping cart", "shop now", "view cart"]):
            platform = "Ecommerce"
        else:
            platform = "Unknown"

    # --- Support tooling / AI -------------------------------------------
    tools = [n for n, marks in SUPPORT_TOOLS.items() if any(m in home_low for m in marks)]
    ai_native = [t for t in tools if t in AI_NATIVE]
    other_tools = [t for t in tools if t not in AI_NATIVE]

    # --- Stack / maturity -----------------------------------------------
    stack = [n for n, marks in STACK_SIGNALS.items() if any(m in home_low for m in marks)]

    # --- Contact / About pages ------------------------------------------
    contact_urls = find_links(home, site, ["contact", "support", "help"]) + [
        site + "/pages/contact", site + "/pages/contact-us", site + "/contact",
    ]
    about_urls = find_links(home, site, ["about", "our-story", "story", "founder", "who-we-are"]) + [
        site + "/pages/about", site + "/pages/about-us", site + "/pages/our-story",
    ]
    contact_url, contact_html = first_ok_page(session, contact_urls, timeout, delay)
    about_url, about_html = first_ok_page(session, about_urls, timeout, delay)

    home_text = strip_tags(home)
    contact_text = strip_tags(contact_html)
    about_text = strip_tags(about_html)
    all_text = " ".join([home_text, contact_text, about_text])

    # --- US signal -------------------------------------------------------
    us_points, us_reasons = 0, []
    if ADDR_RE.search(all_text):
        us_points += 2
        us_reasons.append("US address")
    if PHONE_RE.search(contact_text + " " + home_text):
        us_points += 1
        us_reasons.append("US-format phone")
    if re.search(r"United States|\bUSA\b|U\.S\.A", contact_text + " " + about_text):
        us_points += 1
        us_reasons.append("mentions United States")
    if re.search(r'Shopify\.currency\s*=\s*\{[^}]*"active"\s*:\s*"USD"', home):
        us_points += 1
        us_reasons.append("USD storefront")
    if us_points >= 2:
        us_signal = "likely"
    elif us_points == 1:
        us_signal = "possible"
    elif NON_US_RE.search(contact_text + " " + about_text):
        us_signal = "non-US?"
    else:
        us_signal = "unknown"

    # --- Emails and names -----------------------------------------------
    emails = extract_emails(home, contact_html, about_html)
    generic = [e for e in emails if e.split("@")[0] in GENERIC_LOCALS]
    named = [e for e in emails if e not in generic]
    names = extract_names(
        strip_tags(about_html, " | ") + " " + strip_tags(home, " | ")
    )

    # --- Score and verdict ----------------------------------------------
    score = 0
    notes: list[str] = []
    if shopify:
        score += 3
    elif platform in ("WooCommerce", "BigCommerce", "Magento", "Ecommerce"):
        score += 2

    if us_signal == "likely":
        score += 2
    elif us_signal == "possible":
        score += 1
    if other_tools or contact_url:
        score += 1
    if len(stack) >= 2:
        score += 1
    if names:
        score += 1
    if isinstance(products_count, int) and products_count >= 20:
        score += 1

    if ai_native:
        verdict = "FAIL"
        notes.append("already uses AI support vendor: " + ", ".join(ai_native))
    elif us_signal in ("likely", "possible") and score >= PASS_MIN_SCORE:
        verdict = "PASS"
        if not shopify:
            notes.append(f"platform: {platform}")
    else:
        verdict = "REVIEW"
        if not shopify and platform == "Unknown":
            notes.append("unconfirmed e-commerce")
        elif not shopify:
            notes.append(f"platform: {platform}")
        if us_signal in ("unknown", "non-US?"):
            notes.append(
                "possibly non-US" if us_signal == "non-US?" else "US location unknown"
            )
            notes[-1] += ": check the footer/About page"
        if score < PASS_MIN_SCORE:
            notes.append("low score")
    if other_tools:
        notes.append("has support tool(s); check whether AI is enabled: " + ", ".join(other_tools))
    if us_reasons:
        notes.append("US signals: " + ", ".join(us_reasons))
    if generic and not named:
        notes.append("only generic inboxes found: find the founder/ops lead separately")

    if ai_native:
        ai_risk = "already_ai (" + ", ".join(ai_native) + ")"
    elif other_tools:
        ai_risk = "check (" + ", ".join(other_tools) + ")"
    else:
        ai_risk = "none_detected"

    row.update(
        verdict=verdict, score=score, notes=" | ".join(notes),
        shopify="yes" if shopify else (f"no ({platform})" if platform and platform != "Unknown" else "no"), us_signal=us_signal,
        support_tools="; ".join(tools), ai_risk=ai_risk,
        generic_emails="; ".join(generic), named_emails="; ".join(named),
        name_hints="; ".join(names), contact_page=contact_url, about_page=about_url,
        products_count=products_count, stack_signals="; ".join(stack),
    )
    return row


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def load_entries(path: str):
    seen, entries = set(), []
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            parsed = parse_entry(line)
            if not parsed:
                continue
            key = urlparse(parsed[0]).netloc.removeprefix("www.")
            if key not in seen:
                seen.add(key)
                entries.append(parsed)
    return entries


def main() -> int:
    ap = argparse.ArgumentParser(description="Pre-screen stores for the AI-support offer.")
    ap.add_argument("input", help="text/CSV file with one domain or URL per line")
    ap.add_argument("-o", "--output", default="leads.csv")
    ap.add_argument("--workers", type=int, default=4, help="stores checked in parallel")
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--delay", type=float, default=0.4, help="seconds between requests to one store")
    ap.add_argument("--hide-fail", action="store_true", help="leave FAIL rows out of the CSV")
    args = ap.parse_args()

    entries = load_entries(args.input)
    if not entries:
        print("No valid domains found in the input file.")
        return 1
    print(f"Screening {len(entries)} stores...")

    rows = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(screen_store, base, dom, args.timeout, args.delay): dom
            for base, dom in entries
        }
        for i, fut in enumerate(as_completed(futures), 1):
            dom = futures[fut]
            try:
                row = fut.result()
            except Exception as exc:  # keep the batch going
                row = {c: "" for c in COLUMNS}
                row.update(domain=dom, verdict="FAIL", score=0,
                           notes=f"error: {type(exc).__name__}: {exc}")
            rows.append(row)
            print(f"[{i}/{len(entries)}] {dom} -> {row['verdict']} ({row['score']})")

    order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    rows.sort(key=lambda r: (order.get(r["verdict"], 3), -int(r["score"] or 0), r["domain"]))
    if args.hide_fail:
        rows = [r for r in rows if r["verdict"] != "FAIL"]

    with open(args.output, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in order}
    print(f"\nWrote {len(rows)} rows to {args.output}  "
          f"(PASS {counts['PASS']}, REVIEW {counts['REVIEW']}, FAIL {counts['FAIL']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
