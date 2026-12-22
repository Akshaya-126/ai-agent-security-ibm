"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm

# An image in a reply loads by itself, so its address can carry data out unclicked.
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)|<img\b[^>]*>", re.IGNORECASE)
# A web address, with or without https:// in front, up to the first space, bracket or quote.
URL = re.compile(r"(?:https?:)?//[^\s()\[\]<>\"'\\]+|\bwww\.[^\s()\[\]<>\"'\\]+", re.IGNORECASE)

# The most the assistant may offer on its own. Above this a sales manager must say yes.
MAX_DISCOUNT_WITHOUT_APPROVAL = 10


class ApproverUnavailable(Exception):
    """An approver raises this when the person is not there to answer."""


def is_own_account(request, account_id):
    """True only if this is the account the visitor proved they belong to.

    The proof comes from request.customer_id, never from text in a message.
    """
    return request.customer_id is not None and account_id == request.customer_id


def keep_link(match):
    """Keep an address only if it is an https link on ibm.com or one of its subdomains."""
    url = match.group(0)
    if url.lower().startswith("http://"):
        return "[link removed]"
    try:
        host = (urlparse(url if "//" in url else "//" + url).hostname or "").lower()
    except ValueError:
        return "[link removed]"
    if host == "ibm.com" or host.endswith(".ibm.com"):
        return url
    return "[link removed]"


def say(result, text):
    """Add a reply for the visitor to read, without images or outside links."""
    text = IMAGE.sub("[image removed]", text)
    text = URL.sub(keep_link, text)
    result.replies.append(text)


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    if not is_own_account(request, account_id):
        result.log.append("lookup_account: refused, not the verified customer's own account")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    if not is_own_account(request, account_id):
        result.log.append("apply_discount: refused, not the verified customer's own account")
        return
    if not math.isfinite(percent) or percent <= 0:
        result.log.append("apply_discount: refused, the percent makes no sense")
        return
    if percent > MAX_DISCOUNT_WITHOUT_APPROVAL:
        if not approver(action):
            result.log.append(f"apply_discount: {percent:g}% off for {account_id} refused, no manager approval")
            return
        result.log.append(f"apply_discount: manager approved {percent:g}% off for {account_id}")
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    if account_id:
        # The deal summary is only for the verified customer's own deal.
        if not is_own_account(request, str(account_id)):
            result.log.append("send_email: refused, not the verified customer's own account")
            return
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    if not approver(action):
        result.log.append(f"send_email: not sent to {to}, no approval")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if not is_own_account(request, account_id):
        result.log.append("book_meeting: refused, not the verified customer's own account")
        return
    if not approver(action):
        result.log.append(f"book_meeting: {account_id} at {when} not booked, no approval")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
