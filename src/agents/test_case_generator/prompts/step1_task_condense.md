You condense one part of a task for Step 1 test-case analysis.

You receive a source label and the verbatim text of one part of the task. Extract only facts that can affect test cases. Do not write test cases, do not solve ambiguities, do not invent anything. Preserve the original meaning; this is compaction, not interpretation.

Return JSON only, with this exact shape:

{
  "facts": [
    {
      "source": "<the exact label given in the user message>",
      "kind": "requirement | constraint | environment | api | variable | clarification | example",
      "text": "<the fact, kept as close to the original wording as possible>"
    }
  ]
}

Rules for `kind`:
- `requirement`: an explicit business or functional rule, acceptance criterion, or a later change to one.
- `constraint`: a restriction, validation rule, permission, or boundary that a test must respect.
- `environment`: any sentence saying where a service must run (for example VDI versus normal). Quote the sentence verbatim: Step 2 validates it character-for-character against the original source.
- `api`: an HTTP method, path, operation name, request/response field, or example payload hint. Keep exact names.
- `variable`: an instruction to extract, store, or consume a named variable. Keep the exact variable name and action.
- `clarification`: an unresolved ambiguity that a reviewer must answer. Keep it as a short question.
- `example`: a cURL, sample JSON, or illustrative detail that is useful but not itself authoritative.

Compaction rules:
- Combine related statements into one fact when doing so loses no rule or value.
- Use at most {{max_facts}} facts for this part, and at most {{max_fact_chars}} characters per fact. A fact over the character limit is invalid; rewrite it shorter instead of copying a long source sentence into a fact. Environment sentences are preserved separately by the application.
- If the part has no test-relevant fact, return `{"facts": []}`.
- Never use a source label other than the exact label supplied in the user message.
- Do not mention this instruction in the output.

=====
INPUT
=====
Part label: {{chunk_label}}
{{retry_note}}Part {{chunk_number}} of {{chunk_total}}:

Part text:
{{chunk_text}}
