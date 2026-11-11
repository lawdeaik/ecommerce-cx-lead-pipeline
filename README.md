# AI Customer Care Ops — E-Commerce Lead Qualification Pipeline

Automated pipeline for sourcing, screening, and qualifying DTC e-commerce brands for AI customer support automation.

## What It Does
1. **Store & Stack Screening (`lead_screener.py`, `batch_source_and_enrich.py`):** Crawls Shopify/e-commerce storefronts, detects helpdesk tooling (Gorgias, Re:amaze, Kustomer, Shopify Inbox), and filters out brands already running enterprise AI chatbots.
2. **Customer Pain Extraction (`enrich_reviews_and_pain.py`):** Uses LLM synthesis (Gemini) to extract verified support bottleneck evidence and pain notes.
3. **Campaign Compilation (`generate_top_campaign.py`):** Generates structured outreach sequences tied directly to each brand's live return/shipping policies.

*Sanitized public release from internal AIKON production tooling. All API keys, client lists, and CSV datasets are excluded.*
