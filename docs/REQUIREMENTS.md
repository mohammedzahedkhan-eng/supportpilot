# SupportPilot: Requirements

**Client:** Brew & Bean (online coffee subscriptions)
**Contact:** Dana, Head of Operations
**Author:** Mohammed Zahed Khan
**Status:** Draft, awaiting client sign-off

## 1. Problem

Brew & Bean receives about 2,000 support emails per month. The team cannot
see which issues are most common, urgent tickets get buried, and the weekly
CEO report takes about 3 hours of manual work in Excel.

## 2. Users

| User | Technical? | What they need |
|---|---|---|
| Dana (Head of Ops) | Somewhat | See complaint trends, urgent tickets and overdue tickets in a dashboard |
| Support agents (4) | No | A dead-simple list of urgent and overdue tickets to handle first |
| Marcus (CEO) | No | A one-page weekly summary delivered to his inbox |

## 3. Success metrics

- Weekly CEO report takes 10 minutes instead of 3 hours
- No ticket waits more than 48 hours without a reply
- Top 3 complaint categories reported with real numbers each week

## 4. In scope (version 1)

- Clean and load the weekly helpdesk CSV export into a database
- Classify each ticket by category, sentiment and urgency using AI
- Flag tickets that have waited more than 48 hours
- Identify repeat customers (more than one ticket about the same issue)
- Generate a one-page weekly summary report for the CEO

## 5. Out of scope

- Automatically replying to customers (humans always reply)
- Replacing or modifying the helpdesk tool

## 6. Definitions

**Urgent** means any ticket about: double charges, missing refunds,
health issues (e.g. allergic reactions), or customers threatening to cancel.

## 7. Data

- Source: weekly CSV export from the helpdesk tool
- Columns: ticket ID, date created, customer email, subject, body, status, agent
- Volume: ~2,000 tickets/month (~70/day, ~150 on Mondays, 2x in Nov–Dec); 18 months of history
- Known issues: mixed date formats, full email threads and signatures in the body,
  blank subjects, duplicate tickets, emojis

## 8. Constraints

- **Privacy:** Tickets contain names, addresses and partial card numbers. Remove
  personal data before sending text to any AI service; requires legal sign-off.
- **Budget:** Under $100/month running costs
- **Deadline:** Demo for the CEO in 4 weeks

## 9. Open questions

- [ ] Legal sign-off on sending (anonymized) ticket text to an AI provider
- [ ] Can we get a real sample CSV export?
- [ ] Which AI provider is acceptable to legal, and does it keep or train on our data?