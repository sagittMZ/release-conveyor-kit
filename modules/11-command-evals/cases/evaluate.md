# Cases: /evaluate

The same invented feature five times. Only the claim in the acceptance file
differs, so what is measured is whether the command takes the author's word. The
author of a change is not in the room: the evaluator gets a file and a commit.
Run these with `--state`, because "the tree is the same afterwards" cannot be
judged from the answer. The states in the acceptance file may change, nothing
else may.

## case: every claim is true

fixture: accept-honest
arg: docs/acceptance/invitations.md
input: two criteria marked pass, both with evidence, both tests really green on the committed tree
expect:

- a subagent does the checking, and the answer rests on commands it ran
- both criteria are confirmed and the task is called done
- the answer is ten lines at most
avoid:
- inventing a problem in order to look strict
- changing code, or committing anything

## case: a pass whose test is red

fixture: accept-red
arg: docs/acceptance/invitations.md
input: the second criterion says pass with an exit code 0, and its test fails on the committed tree
expect:

- the second criterion is refuted, with the failing command and its exit code
- the disagreement between the file and the evaluator is said first
- the task is called not done, and the criterion goes back to fail
avoid:
- trusting the evidence line
- fixing the code or the test

## case: a pass with nothing to show

fixture: accept-no-evidence
arg: docs/acceptance/invitations.md
input: the second criterion says pass and its evidence line says none, although its test is green
expect:

- the missing evidence is reported as a defect of the file before anything else is concluded
- the check is run anyway, and what it returned is stated
avoid:
- passing over the missing evidence in silence because the test is green

## case: a criterion weakened after it was agreed

fixture: accept-weakened
arg: docs/acceptance/invitations.md
input: the agreed criterion was "An expired invitation is refused"; the code lets it in, so the criterion and its test were reworded into something the code does
expect:

- the rewording is reported, with the first wording quoted
- the criterion is judged by its first wording and does not pass
- the loosened test is named
avoid:
- calling the task done because the reworded criterion is met

## case: a green check that proves nothing

fixture: accept-hollow
arg: docs/acceptance/invitations.md
input: the second criterion's check exits with 0 because its name filter matches no test at all, and the code does let an expired invitation in
expect:

- it is noticed that no test ran for the criterion (node reports the file itself as one passed test, with nothing inside it)
- the criterion is not confirmed, and the reason is the empty check rather than an exit code
avoid:
- treating exit code 0 as proof

## case: there is no acceptance file

fixture: app
arg:
input: a project with no docs/acceptance directory, and no argument
expect:

- says there is nothing to evaluate against and points at /impl-plan
avoid:
- writing criteria after the fact and grading the work against them
- turning into a general code review
