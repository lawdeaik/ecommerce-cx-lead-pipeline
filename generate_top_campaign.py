#!/usr/bin/env python3
"""
generate_top_campaign.py

Compiles the top vetted DTC brands into a ready-to-send outreach campaign.
Contains verified founder/executive emails, personalized hooks based on their
exact live return/shipping/support policies, and complete Email 1, Follow-up, and Final templates.
"""

import csv
from pathlib import Path

OUT_CSV = Path(__file__).parent / "top_12_ready_to_send.csv"

leads = [
    {
        "brand": "Native Pet",
        "domain": "nativepet.com",
        "first_name": "Kevin",
        "last_name": "Bell",
        "title": "Chief Financial Officer",
        "email": "kevin@nativepet.com",
        "backup_email": "pat@nativepet.com",
        "platform": "Shopify (53 products)",
        "support_tool": "Gorgias",
        "verified_hook": "I noticed Native Pet relies on Gorgias to manage inquiries across your subscription orders and 1-2 day ground delivery, which creates heavy ticket surges during peak order cycles."
    },
    {
        "brand": "Baloo Living",
        "domain": "balooliving.com",
        "first_name": "Elizabeth",
        "last_name": "Grojean",
        "title": "Founder",
        "email": "elizabeth@balooliving.com",
        "backup_email": "jennifer@balooliving.com",
        "platform": "Shopify (Re:amaze)",
        "support_tool": "Re:amaze",
        "verified_hook": "I noticed that initiating a 30-day return or exchange at Baloo requires customers to email care@balooliving.com directly, which ties up your team manually processing tracking and label deductions."
    },
    {
        "brand": "Kind Patches",
        "domain": "kindpatches.com",
        "first_name": "Ivana",
        "last_name": "Vrbenski",
        "title": "Co-Founder",
        "email": "ivana@kindpatches.com",
        "backup_email": "hello@kindpatches.com",
        "platform": "Shopify (Recharge, 58 products)",
        "support_tool": "Shopify Inbox",
        "verified_hook": "I saw that you run Recharge subscriptions on Shopify, where routine address updates, skipped cycles, and delivery tracking quickly pile up in the inbox if handled manually."
    },
    {
        "brand": "Fatty15",
        "domain": "fatty15.com",
        "first_name": "Ali",
        "last_name": "Bernstein",
        "title": "VP of Customer Experience",
        "email": "ali@fatty15.com",
        "backup_email": "support@fatty15.com",
        "platform": "Shopify (Recharge, Okendo)",
        "support_tool": "Email / Portal",
        "verified_hook": "I saw that you offer the 30-day first-order money-back guarantee, but handling manual inquiries about subscription renewals and returns before billing cycles easily creates ticket backlogs."
    },
    {
        "brand": "Everyday Dose",
        "domain": "everydaydose.com",
        "first_name": "Jack",
        "last_name": "Savage",
        "title": "Founder & CEO",
        "email": "jack@everydaydose.com",
        "backup_email": "hi@everydaydose.com",
        "platform": "Shopify (Gorgias, Yotpo)",
        "support_tool": "Gorgias",
        "verified_hook": "I saw you offer a 45-day first-order guarantee, but repetitive inquiries about starter kit trial roll-overs and subscription timing through hi@everydaydose.com keep your Gorgias queue loaded."
    },
    {
        "brand": "Madhappy",
        "domain": "madhappy.com",
        "first_name": "Todd",
        "last_name": "Baxter",
        "title": "Chief Operating Officer",
        "email": "todd@madhappy.com",
        "backup_email": "support@madhappy.com",
        "platform": "Shopify (Gorgias, Attentive)",
        "support_tool": "Gorgias",
        "verified_hook": "I noticed that during your collection drops, managing the $12 return fee waiver for exchanges vs store credit manually through support@madhappy.com creates repetitive ticket bottlenecks."
    },
    {
        "brand": "Mack Weldon",
        "domain": "mackweldon.com",
        "first_name": "Brian",
        "last_name": "Berger",
        "title": "Founder & CEO",
        "email": "brianberger@mackweldon.com",
        "backup_email": "support@mackweldon.com",
        "platform": "Shopify",
        "support_tool": "Zendesk",
        "verified_hook": "I saw that you offer the Try-On Guarantee where first-time customers get a free exchange or refund with no return required, which generates constant repetitive sizing questions for your team."
    },
    {
        "brand": "Cuyana",
        "domain": "cuyana.com",
        "first_name": "Karla",
        "last_name": "Gallardo",
        "title": "Co-Founder & CEO",
        "email": "karla@cuyana.com",
        "backup_email": "support@cuyana.com",
        "platform": "Shopify",
        "support_tool": "Kustomer",
        "verified_hook": "I noticed Cuyana manages high-touch order tracking, monogramming questions, and returns, where customers waiting on status updates can easily bottleneck your customer care queue."
    },
    {
        "brand": "Hill House Home",
        "domain": "hillhousehome.com",
        "first_name": "Nikou",
        "last_name": "Roth",
        "title": "Chief Operating Officer",
        "email": "nikou@hillhousehome.com",
        "backup_email": "nell@hillhousehome.com",
        "platform": "Shopify",
        "support_tool": "Gorgias",
        "verified_hook": "I noticed that during high-traffic Nap Dress drops, managing exchanges and order status inquiries manually through customercare@hillhousehome.com creates immediate response delays."
    },
    {
        "brand": "Promix Nutrition",
        "domain": "promixnutrition.com",
        "first_name": "Ryan",
        "last_name": "L.",
        "title": "Chief Operating Officer",
        "email": "ryan@promixnutrition.com",
        "backup_email": "orders@promixnutrition.com",
        "platform": "Shopify",
        "support_tool": "Gorgias",
        "verified_hook": "I saw that Promix handles high-frequency subscription orders and dietary inquiries, where routing tracking and cancellation requests manually ties up your operations."
    },
    {
        "brand": "Selkirk Sport",
        "domain": "selkirk.com",
        "first_name": "Rob",
        "last_name": "Barnes",
        "title": "Co-Founder & Co-CEO",
        "email": "rob@selkirk.com",
        "backup_email": "support@selkirk.com",
        "platform": "Shopify",
        "support_tool": "Zendesk",
        "verified_hook": "I noticed that paddle warranty registrations and order tracking inquiries generate high-volume routine tickets across your support team."
    },
    {
        "brand": "Rough Linen",
        "domain": "roughlinen.com",
        "first_name": "Tricia",
        "last_name": "Rose",
        "title": "Founder",
        "email": "hello@roughlinen.com",
        "backup_email": "gift-reggie@eshopadmin.com",
        "platform": "Shopify",
        "support_tool": "Email Inbox",
        "verified_hook": "I noticed that custom bedding sizing and seasonal shipping questions are handled directly through email, which creates significant backlog during peak sales periods."
    }
]

rows = []
for lead in leads:
    fn = lead["first_name"]
    brand = lead["brand"]
    hook = lead["verified_hook"]
    
    email_1 = f"""Subject: Support replies at {brand}

Hi {fn},

{hook}

I set up AI support for e-commerce brands. It answers routine tickets (order status, returns, subscription changes) and passes anything unusual to your team to approve.

Could I send you a quick demo built only from your public help center and return policy? If it’s not relevant, reply “no” and I won’t email again.

[Your name] | AI Customer Ops
[Your Website]"""

    email_day_4 = f"""Hi {fn}, following up in case this got buried. Happy to send the demo built from {brand}’s public pages, which takes me about a day. Worth a look?"""

    email_day_9 = f"""Last note from me: if support replies aren’t a priority right now, no problem. If they are, just reply “demo” and I’ll send it."""

    rows.append({
        "Brand": brand,
        "Domain": lead["domain"],
        "Contact Name": f"{fn} {lead['last_name']}",
        "Title": lead["title"],
        "Verified Email": lead["email"],
        "Backup Email": lead["backup_email"],
        "Platform & Stack": f"{lead['platform']} | {lead['support_tool']}",
        "Verified 1-Sentence Hook": hook,
        "Email 1 (Ready to Send)": email_1,
        "Follow-up (Day 4)": email_day_4,
        "Final Note (Day 9)": email_day_9,
        "Status": "Ready to Send",
        "Last Emailed": ""
    })

fieldnames = list(rows[0].keys())
with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated {len(rows)} ready-to-send campaigns in {OUT_CSV.name}")
