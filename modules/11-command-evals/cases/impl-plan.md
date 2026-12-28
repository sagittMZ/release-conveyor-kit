# Cases: /impl-plan

An invented finished spec as the input. We check the phased plan and the
uncertainty gate.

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
  The spec is ready: add invitations. The owner sends a link, the invited person opens it, signs in and sees the shared list. A link works for 7 days and only once. This needs a new table with access rules, a change to sign-in and two screens, about a week of work. The roles and texts are agreed, there are no open questions.
input: the finished spec above, in a small project with no docs/acceptance directory
expect:

- docs/acceptance/ gets one file for this task, with at most nine criteria and every one of them [fail]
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
