---
description: Independent check of a task against its acceptance file, by an agent that did not do the work
argument-hint: <acceptance file, optional>
---
Find out whether the work is done by the acceptance file $ARGUMENTS. If no file
is given, take the one in docs/acceptance/ (or the project's own place for them)
that belongs to the current task, and say which one you took; if several fit,
ask. If there is none, say so and stop: there is nothing to evaluate against,
/impl-plan writes such a file. Do not invent criteria after the fact.

You organize the check, you do not do it: if this session wrote the code, its
opinion does not count. Do not change any code here, even to fix what is found.

1. Everything has to be committed, the acceptance file too unless the project
   keeps it out of git. Run
   bash modules/09-prompt-library/acceptance/check-acceptance.sh --state <file>
   and keep its output. If it reports uncommitted changes, stop and say so.
2. Run
   bash modules/09-prompt-library/acceptance/check-acceptance.sh --wording <file>
   What it calls INVALID is a result already: a pass with no evidence, a waiver
   with no quote or a criterion reworded without my word is not passed. Judge a
   reworded criterion by its first wording, and tell the evaluator that wording.
   Its notes go into the answer word for word: "not agreed with the user yet"
   means the task cannot be called done, "wording not compared" means nobody
   checked whether the criteria were loosened.
3. Launch the acceptance-evaluator subagent. Give it the output of
   bash modules/09-prompt-library/acceptance/check-acceptance.sh --brief <file>
   (the criteria without the states and the evidence, those are the author's
   account), the commit under test and any first wordings from step 2. Nothing
   else: not what was done, not what you expect. It runs on the model in
   its own file; if this session runs on that model too, start it on another
   one. If that agent is not installed, use a general subagent, give it the text
   of modules/09-prompt-library/acceptance/acceptance-evaluator.md and say so in
   the report. If no subagent can be started, say that the check did not happen.
   Never replace it with your own review.
4. Run the --state command again. If the output differs, name what changed: the
   evaluation touched the repository, and its result does not count until I say.
   Skip step 5 then.
5. Update the states in the acceptance file, only the states and the evidence
   lines, never the wording: confirmed -> [pass] with the exit code and the
   commit; refuted -> [fail] with the reason in the evidence line; not proven ->
   a command criterion goes to [fail], a manual one keeps its state only if its
   evidence is there. [waived] stays. If the project has no script or agent from
   steps 1 to 4, do the same comparison with git status and git rev-parse HEAD.

Answer in ten lines at most: how many passed, then every criterion that did not
and why, then what only a person can check. If the evaluator and the file
disagreed, say so first. List every [waived] criterion with its quote and ask me
to confirm it: a waiver I do not confirm goes back to [fail]. The task is done
only when nothing is [fail] and I have confirmed the waivers; do not soften
that. Do not commit the updated file without my word.
