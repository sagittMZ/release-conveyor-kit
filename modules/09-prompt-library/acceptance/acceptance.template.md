# Acceptance: <task>

Base: <commit the work starts from>
Agreed: pending

<!--
Every criterion starts as [fail] and has one of three states:
  [fail]    not shown to work yet, "could not check" included
  [pass]    shown to work, evidence attached
  [waived]  the user decided to go without it, their words quoted
evidence for a command: the exit code and the commit it ran on
evidence for a manual check: date, device, build, path of the screenshot
The wording of a criterion changes only on the user's word. Then add a line
  - amended: "<their words>" <date>
Nine criteria at most. Commit this file before the first commit with code.
-->

## AC-1 [fail] <what the user can see or do when this works>

- check: <a command that fails while the criterion is not met>
- evidence: none

## AC-2 [fail] <what has to be seen on a real device>

- check: manual - <device, build, steps, what must be on the screen>
- evidence: none
