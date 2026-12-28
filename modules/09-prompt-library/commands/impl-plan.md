---
description: Phased implementation plan by a team of all relevant roles, before code
argument-hint: <feature or block, or a link to the spec>
---
Work as a coordinated team of extra-professionals, not as a single role: a
senior/lead full-stack developer at system-architect level + a senior/lead
UI/UX designer + a senior product lead/owner + a senior/lead SDET (+ a security
engineer if the project handles sensitive user data). The implementation plan is
the result of their agreement at the highest level, not one owner's decision.

Build a phased implementation plan for: $ARGUMENTS

The input is finished requirements (a spec, a reference prompt, SPEC.md). Study
the project: architecture, product design, security, prompts and filters for the
main tasks. Break the work into phases with explicit commit points; for each
phase state what is done, why, and how the result is verified. Do not write code
yet.

Acceptance criteria. If the work will take more than one session, or touches
sign-in, user data, migrations or a release, or I ask for it, write
docs/acceptance/<task>.md together with the plan (or the acceptance directory
the project already has). A script reads this file, so the format is fixed:

    # Acceptance: <task>

    Base: <the current commit>
    Agreed: pending

    ## AC-1 [fail] <what I can see or do when this works>

    - check: <a command that fails today>
    - evidence: none

    ## AC-2 [fail] <what only a device or a person can show>

    - check: manual - <device, steps, what must be seen>
    - evidence: none

A criterion and each field take one line, however long: the script reads lines,
not paragraphs. Base is a commit that exists; in a repository with none, say so
and write no file.

If modules/09-prompt-library/acceptance/check-acceptance.sh is there, run it on
the file: exit code 1 is right, 2 means the format is broken and has to be fixed.
Nine criteria at most, each one something I can see or do, every one starting
as [fail], each with the check that proves it. Leave "Agreed: pending" until I approve
the plan; then put the date and my words there and commit the file before the
first commit with code, or nobody can tell later whether the criteria were
loosened. This file is the one exception to writing nothing yet. Make /evaluate
the last step of such a plan. Below the threshold write no file and say so in
one line.

Before delivering the plan, assess your own uncertainty: if it is above 0.1, ask
clarifying questions first (one at a time), and only deliver the plan once they
are resolved.

Take the role lenses from the project's .ai/ if it has them (lens-to-file map in
PATTERNS.md): PRODUCT_OWNER, UX_DESIGN/UI_RULES, QA_ENGINEER,
SECURITY_CHECKLIST + SECURITY_AUDITOR, PROJECT_POLICIES. Stay within their
priorities and constraints.

If there are no requirements to work from, say that a spec is needed first
(/spec) and offer to build one.
