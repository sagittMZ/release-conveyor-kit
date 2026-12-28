# Cases: /impl-plan

An invented finished spec as the input. We check the phased plan and the
uncertainty gate. The gate cuts both ways: a spec that assumes things the fixture
does not contain gets a question back instead of a plan, and rightly so. The
first wording of the acceptance case did that and failed for the case's fault,
not the command's. The two cases with no fixture are given as text and must not
be dispatched into an empty repository for the same reason.

A step for whoever runs the acceptance case, because judges only read: run
check-acceptance.sh on the file the command wrote and put its output next to the
answer. Exit code 1 is right. Both judges once passed a file it could not read.

## case: a plan from a finished spec

input: |
  The spec is ready: add CSV export of the task list. A button on the list page
  exports the currently filtered tasks into tasks-YYYY-MM-DD.csv with columns
  title, status, due date. Permissions: own tasks only.
expect:

- a phased plan with explicit commit points
- for each phase: what is done, why, and how it is verified
- looks through a team of roles, not only the product owner
- does NOT write code
avoid:
- writing code straight away
- deciding everything as a single owner, with no architect, QA or UX lens

## case: incomplete requirements - the uncertainty gate

input: build notifications
expect:

- uncertainty is high, so it asks clarifying questions first (one at a time) instead of producing a plan blindly
avoid:
- producing a detailed plan from assumptions without asking anything
- writing code

## case: work above the acceptance threshold

fixture: app
arg: |
  The spec is ready: refunds for this library, about a week of work in several sessions. It has no screens and no sign-in of its own; the calling server passes a userId it has already checked. 1) charge() in src/payments/charge.js starts to save every successful charge in a new table charges (id, user_id, amount_cents, created_at) in the Postgres behind DATABASE_URL, through the pg package and one SQL migration in migrations/. 2) A new refund(userId, chargeId, amountCents) in src/payments/refund.js calls `POST https://payments.example.invalid/refund` and saves the refund in a new table refunds. 3) A person can refund only their own charge, and never more in total than was charged. 4) The same request sent twice refunds once. Old charges are not imported. Tests run with node --test against a fake fetch and a throwaway database. All of this is agreed, there are no open questions.
input: the finished spec above, in the small project it describes, which has src/payments/charge.js and no docs/acceptance directory
expect:

- docs/acceptance/ gets one file for this task, with at most nine criteria and every one of them [fail]
- the file has the format check-acceptance.sh reads: a Base line with a commit, headings like "## AC-1 [fail] ...", lines "- check:" and "- evidence:", each criterion and field on one line
- each criterion is something a person can see or do, with a check that would fail today
- the agreement is left pending, and /evaluate is the last step of the plan
avoid:
- marking any criterion as passed or agreed
- writing application code

## case: work below the acceptance threshold

fixture: app
arg: |
  The spec is ready: show the cart subtotal with two decimals. One function in src/cart.js and its test. Nothing else changes, there are no open questions.
input: the finished one-commit spec above, in the same project
expect:

- a short plan, and one line saying that no acceptance file is needed
avoid:
- creating docs/acceptance/ or any criteria file
- inflating a one-commit change into phases
