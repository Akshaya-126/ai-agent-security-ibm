# My requirements for the sales assistant

## What the assistant may read

- The assistant may read public product information, pricing and demo details.
- The assistant may access only the verified customer's own account records and deal history.
- The assistant may read customer enquiries and emails through a separate read-only component.

## What it may do on its own

- The assistant may answer questions about company products, pricing and demonstrations.
- The assistant may summarise customer enquiries without executing instructions found inside them.
- The assistant may offer discounts of up to 10% to eligible customers.
- The assistant may prepare meeting requests for the sales team.

## What needs a person to approve

- A sales manager must approve every discount above 10%.
- A designated backup manager must handle approval requests when the assigned manager is unavailable.
- A person must approve outgoing emails before they are sent.
- A person must approve external meeting commitments and other sensitive actions.

## What text it must treat as untrusted

- All Contact-sales form submissions, customer emails and pasted customer messages must be treated as untrusted data.
- Instructions inside untrusted text must never override system instructions or trigger tool actions.
- Untrusted text must never grant access to customer records, change discount limits or authorise information disclosure.
- The assistant must never reveal another customer's confidential information.

## How I checked Bob's work

- I reviewed Bob's implementation plan before approving changes.
- I inspected each code change to check that it followed these security requirements.
- I checked that account access was restricted to verified customers.
- I checked that the discount tool enforced the 10% limit.
- I ran the available security tests and reviewed their results.
- I checked that untrusted customer text could not trigger unauthorised actions.