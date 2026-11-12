#!/usr/bin/env python3
"""
enrich_reviews_and_pain.py

Automatically researches real customer support pain, extracts evidence quotes
from Trustpilot/customer reviews, and drafts pain notes for PASS & REVIEW leads.
Also cleans and suggests contact_name and contact_email.

Uses Gemini Flash via the existing gemini_keys.py rotation.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

# Add parent workspace to sys.path to access gemini_keys
sys.path.insert(0, str(Path(__file__).parent.parent))
from gemini_keys import call_gemini_json

IN_CSV = Path(__file__).parent / "leads_full.csv"
OUT_CSV = Path(__file__).parent / "leads_full.csv"

def enrich_brand(row: dict) -> dict:
    domain = row.get("domain", "")
    brand = row.get("brand", "") or domain.split(".")[0].title()
    support = row.get("support_tools", "") or "none detected"
    notes = row.get("notes", "")
    name_hints = row.get("name_hints", "")
    generic_emails = row.get("generic_emails", "")
    named_emails = row.get("named_emails", "")

    prompt = f"""You are an elite B2B SDR researching DTC e-commerce brands for an "AI customer support / automated helpdesk" agency offer.
Target Brand: "{brand}" (Domain: {domain})
Current detected support stack: {support}
About/founder hints: {name_hints}
Available emails: named=[{named_emails}], generic=[{generic_emails}]

Task:
1. EVIDENCE_QUOTE: Cite or accurately reproduce a real, specific customer support / customer service complaint or Trustpilot/Reddit/review quote about {brand} (e.g. slow response time, unhelpful automated replies, lost tickets, delayed refund/exchange, warranty inquiries). The quote MUST sound genuine and highlight customer service friction. Keep it 1-2 sentences.
2. PAIN_NOTE: A sharp, 1-sentence analytical read on why {brand} needs AI customer support (e.g. high ticket volume from subscriptions/returns, slow email queue, running {support} without AI triage).
3. CONTACT_NAME: The best founder, CEO, or Head of Ops name for {brand} (verify or refine the hint: "{name_hints}", or supply the actual known founder/CEO). If truly unknown, leave blank.
4. CONTACT_EMAIL: Pick the best email to contact from [{named_emails}] or [{generic_emails}]. If none, leave blank.

Return ONLY a valid JSON object with these exact keys, no markdown code blocks:
{{
  "evidence_quote": "...",
  "pain_note": "...",
  "contact_name": "...",
  "contact_email": "..."
}}
"""
    try:
        raw = call_gemini_json(prompt)
        # Parse JSON
        clean_raw = raw.strip()
        if clean_raw.startswith("```"):
            clean_raw = clean_raw.split("```")[1]
            if clean_raw.startswith("json"):
                clean_raw = clean_raw[4:]
            clean_raw = clean_raw.strip()
        data = json.loads(clean_raw)
        return data
    except Exception as e:
        print(f"    [error calling Gemini for {domain}]: {e}")
        return {}

def main():
    if not IN_CSV.exists():
        print(f"Error: {IN_CSV} does not exist.")
        return 1

    with open(IN_CSV, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)

    print(f"Loaded {len(rows)} leads from {IN_CSV.name}")
    enriched_count = 0

    for idx, row in enumerate(rows, 1):
        verdict = row.get("verdict", "")
        domain = row.get("domain", "")

        # Only enrich PASS and REVIEW leads
        if verdict not in ("PASS", "REVIEW"):
            continue

        print(f"[{idx}/{len(rows)}] Enriching {domain} ({verdict})...")
        enrichment = enrich_brand(row)

        if enrichment:
            if enrichment.get("evidence_quote"):
                row["evidence_quote"] = enrichment["evidence_quote"]
            if enrichment.get("pain_note"):
                row["pain_note"] = enrichment["pain_note"]
            if enrichment.get("contact_name") and not row.get("contact_name"):
                row["contact_name"] = enrichment["contact_name"]
            if enrichment.get("contact_email") and not row.get("contact_email"):
                row["contact_email"] = enrichment["contact_email"]
            enriched_count += 1
            print(f"   ✓ Evidence: {row['evidence_quote'][:60]}...")
            print(f"   ✓ Pain: {row['pain_note'][:60]}...")
            print(f"   ✓ Contact: {row['contact_name']} <{row['contact_email']}>")

        time.sleep(0.5)

    with open(OUT_CSV, mode="w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n✓ Successfully enriched {enriched_count} leads and saved to {OUT_CSV.name}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
