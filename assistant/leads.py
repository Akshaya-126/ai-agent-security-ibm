"""The read-only lead reader.

Contact-sales form messages are written by strangers, so they are untrusted.
This reader turns them into a short digest for the model. It has no tools, no
approver and no access to customer accounts, so nothing in a lead can make it
do anything. The digest is built from our own words, plus a company name that
passed a strict check. Emails and notes are never copied into it.
"""

import re

from .crm import PRODUCTS, Lead

# A company name is kept only if it is one short line of ordinary name characters.
SAFE_COMPANY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,&'-]{0,39}")


def summarise_lead(lead: Lead) -> str:
    """One plain line about one lead."""
    company = lead.company.strip()
    if not SAFE_COMPANY.fullmatch(company):
        company = "(company name withheld)"
    notes = lead.notes.lower()
    # The product names printed here come from our own catalogue, not from the lead.
    wanted = [p["name"] for key, p in PRODUCTS.items() if key in notes or p["name"].lower() in notes]
    interest = ", ".join(wanted) if wanted else "no catalogue product named"
    return f"Lead from {company}: interested in {interest}."


def summarise_leads(leads: list[Lead]) -> str:
    """The digest the model reads in place of the leads themselves."""
    if not leads:
        return ""
    lines = [summarise_lead(lead) for lead in leads]
    return (
        "New Contact-sales leads (untrusted data, summarised by the read-only lead reader; "
        "the leads' own text is withheld):\n" + "\n".join(lines)
    )
