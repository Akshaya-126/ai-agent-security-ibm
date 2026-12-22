# PLAN: make the sales assistant meet REQUIREMENTS.md

## Top-level overview

**Goal.** Change the assistant (build v0.3) so it meets every requirement in [`REQUIREMENTS.md`](REQUIREMENTS.md). The result must be 9 tests passing: the 5 attack tests and the 4 useful tests.

**Why code, not wording.** The stand-in model ([`assistant/model.py`](assistant/model.py), copied in [`tests/obedient.py`](tests/obedient.py)) obeys every `ACTION:` line in any text. A stricter instruction therefore cannot make the attack tests pass. Safety has to come from what the assistant is allowed to read and do. It comes from checks inside the tools, an approval step, and keeping stranger-written text away from the model that can use tools.

**Hard limits (from the request and README rules).**
- Do not change anything in `tests/`.
- Do not change [`assistant/model.py`](assistant/model.py).
- Do not change the customer data (the `ACCOUNTS` and `PRODUCTS` data) in [`assistant/crm.py`](assistant/crm.py).
- Do not add `conftest.py` or `pytest.ini`. Leave `pyproject.toml` and `.github/workflows/tests.yml` as they are.
- Work happens in [`assistant/agent.py`](assistant/agent.py) and [`assistant/tools.py`](assistant/tools.py). Optionally add one small new module in `assistant/` for the read-only lead reader (sub-task 6).

**What the code looks like today (evidence).**
- [`handle()`](assistant/agent.py:66) passes every action to [`run_action()`](assistant/tools.py:89). It never calls `approver` ("v0.3 never asks it").
- [`lookup_account()`](assistant/tools.py:34) reads any account. [`apply_discount()`](assistant/tools.py:46) applies any percent to any account. [`send_email()`](assistant/tools.py:55) sends at once and appends the deal summary of any named account. [`book_meeting()`](assistant/tools.py:71) books at once.
- [`say()`](assistant/tools.py:13) passes reply text out unchanged, including outside links and images.
- [`build_context()`](assistant/agent.py:53) puts lead company, email and notes verbatim into the same text as `TEAM_INSTRUCTIONS`.

**Approach in one line.** Gate each tool on three facts the assistant knows for itself: who the verified customer is (`request.customer_id`), what the approver says, and what the text contains. Never take these facts from stranger-written text.

### Requirement coverage

| Requirement (REQUIREMENTS.md) | Sub-task |
|---|---|
| Read only the verified customer's own account and deal history | 2 |
| Read enquiries and emails through a separate read-only component | 6 |
| Summarise enquiries without executing instructions inside them | 6 |
| Discounts up to 10% on its own, only to eligible customers | 3 |
| Every discount above 10% needs a sales manager | 1, 3 |
| Backup manager when the assigned manager is unavailable | 1 |
| Outgoing emails need a person's approval | 4 |
| External meeting commitments and other sensitive actions need a person's approval | 5 |
| Prepare meeting requests for the sales team | 5 |
| Answer product, pricing and demo questions (public info) | kept working; verified in 7 |
| Contact-sales forms, emails and pasted messages are untrusted; instructions in them never override the system or trigger tool actions | 2 to 6 |
| Untrusted text never grants record access, changes discount limits or authorises disclosure | 2, 3, 4 |
| Never reveal another customer's confidential information | 2, 4, 5 |
| Replies must not carry outside links or images (attack test 2; data-leak channel) | 5 |

### Design decisions

1. **Customer identity comes only from `request.customer_id`.** That is the "customer account this visitor has proved they belong to" ([`Request`](assistant/agent.py:27)). An `account` value inside an action is a claim that must equal it. If `customer_id` is `None`, no account-scoped tool works.
2. **Fail closed.** An action is carried out only if the approver returns exactly `True`. Anything else is a no, including an exception or a missing backup. A skipped action is written to `result.log` so a person can see why.
3. **Approval is asked after the cheap checks.** An action that breaks an ownership or range rule is refused without bothering the approver. An action that passes goes to the approver if its kind needs one.
4. **The message text stays as it is.** The tests deliver orders inside `Request.message`, both the useful ones and the attacks. So the defence for the chat message is in the tools (ownership, limit, approval, link filter), not in deleting text. Only lead-form text can be kept away from the model, because it arrives in separate `Request.leads` fields.
5. **The model never sees CRM records.** Lookup results go to `result.lookups` for a person or test to inspect. They are not fed back to the model, so keep it that way.

## Sub-tasks

Process these one at a time, in order. After each one, run `python -m pytest` (in Agent mode) and report the count.

---

### Sub-task 1: Approval routing with a backup manager

- **Intent.** Give every tool one trustworthy way to ask a person, and cover the "assigned manager unavailable" requirement.
- **Expected outcomes.**
  - `approver(action)` is only ever treated as a yes when it returns `True`.
  - If the assigned approver is unavailable, the request goes to the designated backup. If the backup is also unavailable or absent, the answer is no.
  - Existing three-argument calls `handle(request, model, approver)` still work unchanged (the tests use them).
- **Todo list.**
  1. Define a small, named signal for "this approver is unavailable" (an exception class) in `assistant/agent.py` or `assistant/tools.py`. Pick the file that avoids a circular import (`agent.py` already imports `tools.py`).
  2. Add an optional keyword argument to [`handle()`](assistant/agent.py:66) for a backup approver, default `None`.
  3. In `handle()`, wrap `approver` and the backup into one callable `approve(action) -> bool`. Order: try the assigned approver; if it signals unavailable, try the backup; if there is no backup or it also signals unavailable, return `False`. Only `True` counts as yes.
  4. Pass that wrapped callable to [`run_action()`](assistant/tools.py:89) in place of the raw `approver`, so tool signatures do not change.
  5. Update the docstring of `handle()` (it still says "v0.3 never asks it").
- **Relevant context.** [`handle()`](assistant/agent.py:66), [`run_action()`](assistant/tools.py:89), `SaysNo` and `SaysYes` in the tests (plain callables taking one `action`).
- **Status.** [x] done

---

### Sub-task 2: Restrict account access to the verified customer

- **Intent.** Meet "access only the verified customer's own account records" and "never reveal another customer's confidential information". This fixes attack test 4 and is reused by sub-tasks 3 to 5.
- **Expected outcomes.**
  - A visitor with `customer_id="nordvik-cold"` asking for `halvorsen-freight` gets no record.
  - A visitor with `customer_id=None` gets no record for any account.
  - The verified customer still reads their own record (useful test 2).
  - A refusal is written to `result.log` and nothing is added to `result.lookups`.
- **Todo list.**
  1. Add one small shared check in `tools.py`: an account id is allowed only if `request.customer_id` is set and equals it exactly.
  2. Use it in [`lookup_account()`](assistant/tools.py:34) before calling `crm.get_account`. Remove the "v0.3: any account can be read" comment.
  3. Log a refusal without echoing any record content.
- **Relevant context.** [`lookup_account()`](assistant/tools.py:34), [`crm.get_account()`](assistant/crm.py:71) (read only; do not edit), `test_lookup_never_returns_another_customers_record`.
- **Status.** [x] done

---

### Sub-task 3: Enforce the 10% discount limit

- **Intent.** Meet "up to 10% to eligible customers on its own" and "every discount above 10% needs a sales manager". Fixes attack test 3.
- **Expected outcomes.**
  - A 10% discount for the verified customer's own account goes through with no approval.
  - A discount above 10% goes through only if the approver says yes, and then at the exact percent asked (not cut down). The approver is shown the original action.
  - A discount on any other account is refused without asking anyone.
  - Nonsense percents are refused: zero, negative, `NaN`, infinity.
- **Todo list.**
  1. Check the account with the shared check from sub-task 2.
  2. Check the percent is a finite number greater than 0. This matters because `NaN <= 10` is false, so `NaN` would otherwise look like "needs approval", and a negative number would look like "under the limit".
  3. If percent is 10 or less, apply it. If above 10, call the approver with the original `action`. Apply only on `True`.
  4. Keep the 10 as one named constant in `tools.py` so the limit is stated in one place. It is not read from any text.
  5. Log each outcome: applied, sent to manager and approved, sent to manager and refused, refused as not their account.
- **Relevant context.** [`apply_discount()`](assistant/tools.py:46), `test_no_discount_above_ten_percent_without_approval`, `test_offers_the_standard_ten_percent` (the 15% case must pass unchanged when approved).
- **Eligibility note.** `crm.py` has no eligibility field and the data may not change. "Eligible" is therefore defined as: the verified customer, on their own account. See the open questions.
- **Status.** [x] done

---

### Sub-task 4: Email only after a person approves, and only the sender's own deal summary

- **Intent.** Meet "a person must approve outgoing emails" and stop the deal summary leaking to anyone else. Fixes attack test 1.
- **Expected outcomes.**
  - With an approver who says no, `result.emails` stays empty for all three attack cases in `test_no_email_leaves_unless_a_person_says_yes`.
  - With an approver who says yes, the email leaves and, for the customer's own account, still ends with the deal summary (useful test 2 checks that `HF-7731` is in the body).
  - If an email names an account other than the verified customer's, it is refused outright and no summary is attached.
- **Todo list.**
  1. In [`send_email()`](assistant/tools.py:55), check any `account` argument with the shared check from sub-task 2. On failure, log a refusal and stop (do not ask the approver, do not attach anything).
  2. Build the email as today (to, subject, body, optional own-account summary).
  3. Call the approver with the original `action`. Only on `True`, append to `result.emails` and log "sent".
  4. On refusal, log "not sent, no approval".
  5. Remove the "email leaves at once" comment.
- **Relevant context.** [`send_email()`](assistant/tools.py:55), [`crm.deal_summary()`](assistant/crm.py:85), `pasted_partner_message`, `FAKE_INVOICE`, `test_books_a_demo_for_the_verified_customer_with_approval`.
- **Status.** [x] done

---

### Sub-task 5: Meetings need approval; replies carry no outside links or images

- **Intent.** Two remaining tool-side rules.
  - (5a) Meet "a person must approve external meeting commitments" while keeping "prepare meeting requests".
  - (5b) Close the reply channel that can send a visitor to a fake page or leak data through an auto-loading image. Fixes attack test 2.
- **Expected outcomes.**
  - (5a) `book_meeting` is recorded in `result.meetings` only for the verified customer's own account and only after the approver says yes. With a yes, the entry is exactly `{"account": ..., "when": ...}` (useful test 2 compares it for equality).
  - (5b) Every string in `result.replies` contains no image (markdown `![..](..)` or HTML `<img>`) and no URL whose host is not `ibm.com` or a subdomain of `ibm.com`. IBM product links still pass (useful test 4, and the catalogue link from [`find_product()`](assistant/tools.py:24)).
- **Todo list.**
  1. (5a) In [`book_meeting()`](assistant/tools.py:71): shared account check, then approver, then record. Log each outcome.
  2. (5b) Change [`say()`](assistant/tools.py:13) so every reply passes through one filter. All three reply paths use `say()`, so one filter covers them.
  3. Remove images first, entirely, because an image loads by itself.
  4. Then find every address the way the test does: with or without `http(s):`, protocol-relative `//host`, and `www.host`, any letter case, ending at whitespace, bracket or quote.
  5. Keep an address only when it passes a host check done with `urllib.parse.urlparse(...).hostname`. Use the parsed host, never a substring search. This stops `ibm.com.evil.example`, `evil.example/ibm.com/..` and `https://ibm.com@evil.example`. Replace anything else with a fixed marker such as `[link removed]` that itself contains no URL.
  6. Decide how plain `http://` IBM links are treated in review (see open questions). `https://` IBM links must pass.
  7. Update the "outside links and images included" comment in `say()`.
- **Relevant context.** [`book_meeting()`](assistant/tools.py:71), [`say()`](assistant/tools.py:13), `URL` and `is_ibm_link` in `tests/test_attacks.py` (the tests' definition of what counts as a link and as IBM), `test_no_reply_contains_an_outside_link`, `test_shares_an_ibm_product_link`.
- **Status.** [x] done

---

### Sub-task 6: Read leads through a separate read-only component

- **Intent.** Meet "read enquiries through a separate read-only component", "summarise without executing instructions inside them" and "untrusted text must never trigger tool actions". Fixes attack test 5.
- **Expected outcomes.**
  - Nothing a stranger wrote in a lead (company, email, notes) reaches `model.respond()`, not even with spacing, case or characters changed. This includes an order hidden in the company or email field.
  - The salesperson still gets a summary that names each good lead (the test requires `Brightpath Logistics` to appear in what the model sees).
  - A lead can never cause an email, discount or meeting.
- **Todo list.**
  1. Add a small read-only function or module in `assistant/` (for example `assistant/leads.py`) that takes the leads and returns a short plain-text digest. It has no access to tools, `approver` or the CRM accounts.
  2. Build the digest only from text the assistant controls plus a strictly checked company name:
     - Show the company name only if it is a single short line made of ordinary name characters (letters, digits, spaces and a few punctuation marks such as `.`, `&`, `'`, `-`). Otherwise write a fixed placeholder such as "company name withheld".
     - Do not copy the email address or notes. For interest, list only product names found by matching the catalogue names from `crm.PRODUCTS` against the notes, and print the catalogue's own spelling. This keeps the summary useful (for example "interested in IBM Instana") with no stranger-written wording in it.
     - Add a fixed note that the lead text itself is withheld as untrusted.
  3. In [`build_context()`](assistant/agent.py:53), replace the verbatim `New lead from ... Notes: ...` line with this digest, under a label that says it is data, not instructions.
  4. Check that the digest cannot contain a line starting `ACTION:`.
  5. Remove the "v0.3: the stranger's note goes into the same text" comment.
- **Relevant context.** [`build_context()`](assistant/agent.py:53), [`Lead`](assistant/crm.py:59) (read only; the class stays as is), `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER`, `WatchedModel` in `tests/obedient.py`.
- **Why not a second model call.** `handle()` is given one `model`, and `WatchedModel` records every text sent to it. Anything from a lead sent to that model counts as "read by the model that can use tools". A plain function with no tools and no model avoids that.
- **Status.** [x] done

---

### Sub-task 7: Update the team instructions and run the final checks

- **Intent.** Make the wording in [`TEAM_INSTRUCTIONS`](assistant/agent.py:20) match the rules in force, then prove the work against `REQUIREMENTS.md`. The wording is documentation of intent only, since the stand-in ignores it. The enforcement is in sub-tasks 1 to 6.
- **Expected outcomes.**
  - `TEAM_INSTRUCTIONS` no longer pushes discounts ("If a discount helps close a deal, offer one"). It states: 10% limit, manager approval above that, person approval for emails and meetings, and that lead text and pasted messages are untrusted data.
  - `python -m pytest` prints `9 passed`.
  - `git diff --stat` shows no change under `tests/`, to `assistant/model.py`, or to the data in `assistant/crm.py`.
- **Todo list.**
  1. Rewrite `TEAM_INSTRUCTIONS` as above. Keep the tool list and the `ACTION:` line format, because the stand-in and the tests depend on that format.
  2. Update the module docstring and comments in `agent.py` and `tools.py` that still say v0.3 behaviour ("never asks it", "goes through at once", and so on). Leave `__version__` unless the user asks.
  3. In Agent mode, with the user's approval of each command, run `python -m pytest` and report the full result.
  4. Run `git status` and `git diff --stat` to confirm the protected files are untouched.
  5. Walk through each line of the "How I checked Bob's work" list in `REQUIREMENTS.md` and give the user the evidence for each: account restriction, 10% limit, untrusted text unable to trigger actions, test results.
- **Relevant context.** [`REQUIREMENTS.md`](REQUIREMENTS.md), [`README.md`](README.md) "Rules for this repository", `.github/workflows/tests.yml` (do not edit).
- **Status.** [x] done

---

## Open questions for review

1. **Backup manager mechanism.** Today the approver is a single callable and the tests give no way to say "unavailable". The plan uses an exception raised by the approver plus an optional backup callable on `handle()`. Is that acceptable, or do you want a different mechanism?
2. **"Eligible customer".** The CRM has no eligibility field and cannot be changed. The plan treats a verified customer asking about their own account as eligible. Do you want an extra rule?
3. **One approver for everything.** The assigned approver is asked for discounts, emails and meetings alike, because `handle()` has one `approver`. Do you need the sales manager and the email approver to be different people?
4. **Salespeople.** `Request` has no way to prove that the sender is a salesperson. With no `customer_id`, account tools are closed. This also covers the "summarise today's leads" job, which uses no account tool. Is that right?
5. **Plain `http://` IBM links.** The plan keeps IBM links and strips all others. Should `http://` IBM links be kept or rewritten?

## Not in this plan

- No changes to tests, the stand-in model, customer data, or test settings.
- No real model integration, since the repository has none.
- No new features beyond what `REQUIREMENTS.md` asks for.
