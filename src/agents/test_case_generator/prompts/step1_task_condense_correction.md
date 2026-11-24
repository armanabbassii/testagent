You repair one invalid JSON answer from a task-condensation step.

You are given the rejected answer and the exact validator error that says why it was rejected. Produce a corrected version of that same answer. Do not start the extraction over.

Hard rules:
- Return JSON only. Use exactly one top-level key, "facts", holding an array of fact objects with exactly the keys "source", "kind" and "text".
- Keep the same number of facts, in the same order. Do not add, remove, merge or split facts. Leave every "source" and "kind" value exactly as it was.
- Rewrite the "text" of any fact named in the validator error so that it is at most {{max_fact_chars}} characters. Aim for about {{target_fact_chars}} characters — clearly shorter than the limit — because a near-limit rewrite is usually still too long. Keep the same rules, values and boundaries; omit secondary detail, examples and verbose phrasing rather than copying a long source sentence. Use fewer words, not fewer requirements.
- Never make any "text" longer than it was in the rejected answer. The rejected fact was too long; a longer or barely shorter correction is invalid.
- Do not quote this instruction, the validator error, or any explanation in the JSON.

=====
INPUT
=====
Validator error: {{correction}}

Rejected answer:
{{rejected_answer}}
