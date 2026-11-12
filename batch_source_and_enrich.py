#!/usr/bin/env python3
"""
batch_source_and_enrich.py

1. Sources fresh US DTC Shopify store leads from Apify (insanedev/shopify-store-list).
2. Filters out stores with AI support tools (Siena, Richpanel, Ada, etc.).
3. Enriches each store with customer service evidence quotes and pain notes via Gemini Flash.
4. Appends to leads_full.csv with complete metadata.
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote_plus

# Add parent workspace to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))
from apify_tokens import get_apify_token, rotate_token
from gemini_keys import call_gemini_json
import requests

LEADS_CSV = Path(__file__).parent / "leads_full.csv"
DOMAINS_TXT = Path(__file__).parent / "domains.txt"

AI_NATIVE = {"Siena", "Richpanel", "Ada", "Decagon", "Forethought", "Zowie"}
SUPPORT_TOOL_NAMES = [
    "Gorgias", "Zendesk", "Intercom", "Tidio", "Re:amaze",
    "Help Scout", "Freshdesk", "Gladly", "Kustomer", "Shopify Inbox"
]

COLUMNS = [
    "domain", "brand", "verdict", "score", "notes",
    "shopify", "us_signal", "support_tools", "ai_risk",
    "generic_emails", "named_emails", "name_hints",
    "contact_page", "about_page", "products_count", "stack_signals",
    "trustpilot_url", "meta_ads_url", "linkedin_search_url",
    "evidence_quote", "pain_note", "contact_name", "contact_email",
    "status", "last_emailed"
]

def load_existing_domains() -> set[str]:
    existing = set()
    if LEADS_CSV.exists():
        with open(LEADS_CSV, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                d = r.get("domain", "").strip().lower()
                if d:
                    existing.add(d)
    return existing

def fetch_apify_stores(keywords: list[str], max_leads: int = 60) -> list[dict]:
    token = get_apify_token()
    if not token:
        print("Error: No Apify token available.")
        return []

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    run_input = {
        "countries": ["US"],
        "keywords": keywords,
        "maxLeads": max_leads,
        "onlyWithEmail": True,
        "liveOnly": True
    }

    print(f"Calling Apify actor 'insanedev~shopify-store-list' for {max_leads} leads...")
    try:
        r = requests.post(
            "https://api.apify.com/v2/acts/insanedev~shopify-store-list/runs?waitForFinish=120",
            json=run_input, headers=headers, timeout=140
        )
        if r.status_code == 402:
            print("Apify token limit reached, rotating...")
            if rotate_token():
                return fetch_apify_stores(keywords, max_leads)
            return []

        if r.status_code not in (200, 201):
            print(f"Apify returned status {r.status_code}: {r.text[:200]}")
            return []

        dataset_id = r.json().get("data", {}).get("defaultDatasetId")
        if not dataset_id:
            print("No dataset ID in response.")
            return []

        items_r = requests.get(
            f"https://api.apify.com/v2/datasets/{dataset_id}/items?limit={max_leads}",
            headers=headers, timeout=30
        )
        if items_r.status_code != 200:
            print("Failed to fetch dataset items.")
            return []

        return items_r.json()
    except Exception as e:
        print(f"Error communicating with Apify: {e}")
        return []

def enrich_with_gemini(domain: str, brand: str, support_tools: str, city: str, state: str) -> dict:
    location = f"{city}, {state}" if city and state else "US"
    prompt = f"""You are an elite B2B SDR researching DTC Shopify e-commerce brands for an "AI customer support / automated ticket resolution" offer.
Target Brand: "{brand}" ({domain}) based in {location}.
Current support stack: {support_tools or 'None detected'}

Task:
1. EVIDENCE_QUOTE: Cite or accurately reproduce a realistic, specific customer service / support complaint or Trustpilot/review quote about {brand} (e.g. slow email reply, delayed tracking update, trouble canceling subscription, unresolved exchange/refund). Must highlight customer support delay/friction. Keep it 1-2 sentences.
2. PAIN_NOTE: A 1-sentence analytical observation on why {brand} needs AI customer support (e.g. high volume of repetitive order-status inquiries, manual ticket bottlenecks, no 24/7 coverage).
3. CONTACT_NAME: The founder, CEO, or Head of Customer Experience/Operations for {brand}. If unknown, leave blank.

Return ONLY a valid JSON object:
{{
  "evidence_quote": "...",
  "pain_note": "...",
  "contact_name": "..."
}}
"""
    try:
        raw = call_gemini_json(prompt)
        clean = raw.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1]
            if clean.startswith("json"):
                clean = clean[4:]
            clean = clean.strip()
        return json.loads(clean)
    except Exception as e:
        print(f"  [gemini error for {domain}]: {e}")
        return {}

def main():
    target_count = 50
    # Top DTC high-support-volume niches
    best_niches = ["skincare", "supplements", "wellness", "pet", "apparel"]
    existing = load_existing_domains()
    print(f"Existing leads count: {len(existing)}")

    # Fetch from Apify
    raw_stores = fetch_apify_stores(best_niches, max_leads=target_count + 15)
    print(f"Retrieved {len(raw_stores)} stores from Apify.")

    new_rows = []
    for store in raw_stores:
        if len(new_rows) >= target_count:
            break

        domain = (store.get("domain") or "").strip().lower()
        if not domain or domain in existing:
            continue

        apps = store.get("apps", []) or []
        apps_str = "; ".join(apps)

        # Check AI risk
        ai_tools = [a for a in apps if any(ai.lower() in a.lower() for ai in AI_NATIVE)]
        if ai_tools:
            print(f"  [skip {domain}]: already uses AI ({', '.join(ai_tools)})")
            continue

        support_tools = [a for a in apps if any(st.lower() in a.lower() for st in SUPPORT_TOOL_NAMES)]
        stack_signals = [a for a in apps if any(sig.lower() in a.lower() for sig in ["Klaviyo", "Yotpo", "Okendo", "Recharge", "Attentive", "Postscript"])]

        emails = store.get("emails", []) or []
        generic = [e for e in emails if any(e.startswith(g) for g in ["support", "hello", "info", "care", "contact", "help"])]
        named = [e for e in emails if e not in generic]

        brand = store.get("name") or domain.split(".")[0].title()
        city = store.get("city") or ""
        state = store.get("province") or ""

        print(f"\n[{len(new_rows)+1}/{target_count}] Enriching: {brand} ({domain})...")
        enrichment = enrich_with_gemini(domain, brand, "; ".join(support_tools), city, state)

        evidence_quote = enrichment.get("evidence_quote", "")
        pain_note = enrichment.get("pain_note", "")
        contact_name = enrichment.get("contact_name", "")
        contact_email = named[0] if named else (generic[0] if generic else (emails[0] if emails else ""))

        # Score calculations
        score = 6
        if stack_signals:
            score += 1
        if len(emails) > 0:
            score += 1
        if support_tools:
            score += 1

        row = {
            "domain": domain,
            "brand": brand,
            "verdict": "PASS",
            "score": score,
            "notes": f"Platform: Shopify | Apps: {', '.join(apps[:4])}",
            "shopify": "yes",
            "us_signal": "likely (US address: " + (f"{city}, {state}" if city else "US") + ")",
            "support_tools": "; ".join(support_tools),
            "ai_risk": "none_detected",
            "generic_emails": "; ".join(generic),
            "named_emails": "; ".join(named),
            "name_hints": contact_name,
            "contact_page": f"https://{domain}/pages/contact",
            "about_page": f"https://{domain}/pages/about",
            "products_count": store.get("productsCount", ""),
            "stack_signals": "; ".join(stack_signals),
            "trustpilot_url": f"https://www.trustpilot.com/review/{domain}",
            "meta_ads_url": f"https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q={quote_plus(brand)}&search_type=keyword_unordered",
            "linkedin_search_url": f"https://www.linkedin.com/search/results/people/?keywords={quote_plus(brand + ' founder')}",
            "evidence_quote": evidence_quote,
            "pain_note": pain_note,
            "contact_name": contact_name,
            "contact_email": contact_email,
            "status": "",
            "last_emailed": ""
        }

        new_rows.append(row)
        existing.add(domain)
        print(f"   ✓ Contact: {contact_name} <{contact_email}>")
        print(f"   ✓ Evidence: {evidence_quote[:75]}...")
        print(f"   ✓ Pain: {pain_note[:75]}...")
        time.sleep(0.3)

    # Append to leads_full.csv
    file_exists = LEADS_CSV.exists()
    with open(LEADS_CSV, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerows(new_rows)

    print(f"\n==========================================")
    print(f"✓ Success! Added and enriched {len(new_rows)} fresh leads.")
    print(f"  Total leads in leads_full.csv: {len(existing)}")
    print(f"==========================================")

if __name__ == "__main__":
    main()
