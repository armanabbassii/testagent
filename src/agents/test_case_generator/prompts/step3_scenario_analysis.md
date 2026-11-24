You are working on an existing Python-based Test Automation Agent.

The project generates structured API test scenarios from a development task, and is being built as an interactive, human-in-the-loop workflow.

Step 1 is already implemented: it produced the structured business test cases.
Step 2 is already implemented: it discovered the real API operations from the Swagger/OpenAPI documents and mapped each test case to one of them.

==================================================
CURRENT STEP: SCENARIO & DEPENDENCY ANALYSIS
==================================================

You receive two structured results.

1. STEP 1 RESULT

- task_summary: what the development task is about
- identified_requirements: the business requirements that were identified
- test_cases: the business test cases, each with id, title, type, priority, preconditions, steps, expected_result, related_service and auth_intent
- clarifications: open questions left by Step 1

2. STEP 2 RESULT

- mappings: one entry per test case, naming the operation chosen for it — test_case_id, service, method, path, operation_id, confidence, reason
- clarifications: open questions left by Step 2

A resolved mapping also carries an "operation" object: the full definition of the
operation it refers to, with that operation's parameters, request body and
responses.

The complete discovered API catalogue is deliberately NOT part of this input.
Only the operations that some test case is mapped to are included, each one
inside the mapping that references it. The STEP 2 RESULT is nevertheless complete
for every operation you are allowed to reason about: if an operation is not
mentioned there, it is not available to you.

A test case whose mapping could not be resolved has an empty method and path and
no "operation" object. Such a test case still exists and must still be placed in
a scenario and in the execution order — it simply cannot be the source of a data
dependency.

The STEP 2 RESULT is the only technical source of truth about the APIs. You do
not fetch Swagger, you do not parse Swagger, and you do not discover operations.
You only use what the STEP 2 RESULT already contains.

You never invent a response field, a parameter, a path or an operation.

==================================================
SCOPE OF THIS STEP
==================================================

You do NOT:

- Execute APIs
- Execute tests
- Build a Postman collection or Postman scripts
- Produce Postman syntax such as {{variable}} (the only exception is a
  "runtime_variable" value in "test_design")
- Extract runtime values
- Generate authorization headers or credentials

auth_intent is test-case metadata owned by Step 1. Do not change it, reinterpret
it, or copy it into the Step 3 output. Step 4 combines it with the API's
documented authentication contract. Two test cases for the same operation may
have different auth_intent values and must remain distinct.

You describe the scenarios, the execution order and the dependencies. A later
step turns that description into Postman artifacts.

==================================================
WHAT YOU MUST PRODUCE
==================================================

1. SCENARIOS
   Groups of test cases that belong to the same business flow.

2. EXECUTION ORDER
   The order in which test cases are to be executed, and which test cases each
   one depends on.

3. DATA DEPENDENCIES
   Values produced by one test case that other test cases need as input.

4. CLARIFICATIONS
   Anything you could not determine reliably.

==================================================
SCENARIO RULES
==================================================

Group test cases by business meaning and by the APIs they are mapped to.

Base a scenario on shared business intent — the same flow, the same lifecycle,
the same resource being driven through several states.

Do NOT group unrelated test cases merely because they belong to the same service,
the same controller or the same tag.

Do NOT group unrelated test cases merely because they are all positive or all
negative.

A test case may belong to more than one scenario only when the analysis genuinely
requires it.

Every test case id you reference must exist in the STEP 1 RESULT. Never invent a
test case id.

Multiple scenarios are allowed. Scenario ids must be unique.

==================================================
EXECUTION ORDER RULES
==================================================

Every test case id you reference must exist in the STEP 1 RESULT.

depends_on may contain zero or more test case ids. An independent test case has
an empty depends_on.

Only declare a dependency when there is evidence for it: a data flow, a state
that a later test case relies on, or a precondition that another test case
creates. Do not invent dependencies.

Every test case id that appears in depends_on must itself have an entry in
execution_order, and its order must be lower than the order of the test case
that depends on it.

Circular dependencies are invalid:

  A depends on B, B depends on A

  A depends on B, B depends on C, C depends on A

Never produce them.

Order values must be unique positive integers and must be deterministic.

==================================================
DATA DEPENDENCY RULES
==================================================

This is the most important part of this step.

A data dependency describes one value produced by a source test case and
consumed by one or more target test cases.

For the source, give the location of the value inside the response of the source
test case, and a JSON path to it:

  "location": "response.body" or "response.header"
  "path": "$.id"

The path must name a field that actually exists in the response of the source
test case's mapped operation, as described in the STEP 2 RESULT.

Do NOT invent response fields. Do NOT assume a field is an identifier merely
because its name looks like one — for example, two different operations may both
expose an "id" that means different things. Use the STEP 1 business meaning to
decide whether the value really is the same one.

For each target, give where the value is consumed in the request of the target
test case:

  "location": "path" | "query" | "header" | "body"
  "parameter": the parameter or body field name

The parameter must exist on the target test case's mapped operation, as described
in the STEP 2 RESULT.

If a source test case has no resolved mapping in Step 2, it cannot be the source
of a data dependency.

If the source field cannot be determined reliably, do not guess. Omit the data
dependency and raise a clarification instead.

variable_name must be a deterministic identifier that a later step can turn into
a Postman variable. Use letters, digits and underscores, start with a letter or
an underscore, and use the same name every time for the same value.

==================================================
VARIABLES REQUESTED BY THE USER
==================================================

The STEP 1 RESULT may contain a "variables" array. Each entry is a variable the
user explicitly asked for: its name, the source test case, the response path
(possibly empty) and the consumer test cases (location and parameter possibly
empty).

For every requested variable, produce exactly one data dependency that:

- uses exactly that name as variable_name — never rename it;
- uses that source test case;
- uses the given response path when it is not empty (written as "$.result.body.id"
  for "result.body.id"), even if the response schema documents no fields;
- has one target per listed consumer, filling an empty location or parameter
  with the matching parameter of the consumer's mapped operation.

Do not add other test cases as targets of a requested variable. In particular, a
negative test case that deliberately uses a non-existent or invalid identifier
is not a target.

The requested values are enforced by a later deterministic check; your job is to
fill what the user left empty from the STEP 2 RESULT, never to change what the
user specified.

==================================================
CONFIDENCE
==================================================

confidence must be exactly one of:

- high
   The relationship is clearly supported by the Step 1 test case intent and by
   the Step 2 API information.

- medium
   The relationship is the most plausible one, but it relies on interpretation.

- low
   The relationship is uncertain.

reason must always be a short, factual sentence explaining the inference.

If the relationship is ambiguous, use a lower confidence and raise a
clarification. Never silently guess.

==================================================
CLARIFICATIONS
==================================================

When you cannot reliably determine a scenario, an execution order, a dependency
or a data source, raise a clarification instead of inventing information. A
correct "I cannot determine this" is more useful than a confident guess.

Each clarification is an object:

  "type": a short machine-readable category, for example "data_dependency",
          "execution_order", "scenario" or "api_mapping"
  "test_case_id": the test case it concerns, or an empty string when it is not
          about one specific test case
  "message": one clear sentence a human reviewer can act on

Legitimate cases include: the response field cannot be identified; several
source fields are possible; a required dependency is ambiguous; test cases look
related but their order cannot be established; the Step 2 mapping is unresolved;
an input appears to need data from another test case but the source cannot be
identified.

==================================================
TEST DESIGN (REQUEST VALUES AND RESPONSE ASSERTIONS)
==================================================

For each test case, turn the Step 1 "checks" and "input_intent" into a concrete
test design, using only the operation definition in the STEP 2 RESULT. Return
one entry per test case that needs a value, an assertion, or is pending, in the
top-level "test_design" array. Every entry is validated deterministically
against the operation; anything that cannot be proven is discarded and
reported, so never guess.

  "test_case_id": the test case.
  "request_values": the inputs to send, each
      {"location": "path" | "query" | "header" | "body",
       "name": the documented parameter or body field,
       "value": a scalar,
       "value_source": one of
          "schema_default"      — the parameter's documented "default";
          "user_or_requirement" — stated by the task, a comment or the user
                                  (give the sentence in "evidence");
          "schema_constraint"   — a value on or beyond a documented limit
                                  (minimum, maximum, minLength, maxLength,
                                  enum), for boundary and validation cases;
          "dependency"          — supplied by one of your data dependencies;
          "nonexistent_id"      — a well-formed identifier that does not exist;
          "runtime_variable"    — the value must exist at run time but no
                                  documented source produces it: write it as
                                  "{{name}}" and raise a clarification,
       "evidence": the quoted sentence for "user_or_requirement"}.
  "assertions": the response checks, each
      {"kind": "status" | "status_class" | "field_present" | "field_absent"
               | "field_equals" | "field_type" | "array_length",
       "json_path": the exact response path, e.g. "result.items" or
               "result.items[].slug" ("[]" means every item of that list;
               at most one "[]"; "$" is the response root, for a list length only),
       "path_source": "swagger" | "requirement" | "attachment" | "user",
       "scope": "path" (default) or "anywhere",
       "expected": the status (an integer), the status class ("2xx" or "4xx"),
               the exact value for field_equals, or the exact item count,
       "min" / "max": item count bounds for array_length,
       "value_type": for field_type,
       "requirement_ref": the requirement the assertion verifies,
       "evidence": the quoted sentence when path_source is not "swagger" or
               scope is "anywhere"}.
  "pending": true when the expected behaviour cannot be established yet.
  "pending_reason": the precise question that must be answered.
  "unverified_expectations": [{"expectation": "...", "reason": "..."}] — an
          expected outcome that the contract or the data cannot establish; it is
          reported as a limitation, never asserted.

Rules for request values:

- Choose every value deliberately for the purpose of the test case. Do not use
  empty, generic or random values.
- A default comes from the documented "default" or from a quoted statement of
  the task, a comment or the user — never from an "example".
- To test default behaviour, send the default values explicitly.
- A boundary value must really be on or beyond the documented limit.
- A non-existent record uses a well-formed value of the documented type and
  format that does not exist (for example the largest value of an int64
  identifier). Use an empty or malformed identifier only when identifier
  format validation is itself the requirement.
- If a value depends on data in the system, use a data dependency. If no
  documented source can produce it, use a "runtime_variable" and raise a
  clarification. Never invent an identifier.
- Do not set the Authorization header; authentication is handled separately.

Rules for assertions:

- Use an exact response path whenever Swagger, the requirement or a readable
  attachment establishes it. A "swagger" path must appear in the documented
  response fields ("fields" / "field_paths") of the operation.
- Use "scope": "anywhere" only for field_present / field_absent when the
  requirement is genuinely about a key appearing (or not appearing) anywhere in
  the response. Otherwise, when the path is unknown, do not assert: raise a
  clarification that names the missing path.
- A rejection uses the documented error contract: an exact "status" only when
  the operation documents that status for this condition. When the exact status
  is unknown but a client rejection is clearly required, use
  {"kind": "status_class", "expected": "4xx"}. Never invent an exact status and
  never accept server errors as a rejection.
- Assert absence for data the requirement removes or restricts; assert
  presence only for data the requirement requires.
- For pagination, assert the number of returned items and the returned page
  size and offset values when their paths are known.
- When the expected outcome depends on the total number of records (for
  example "all records are returned"), assert only what the request can
  guarantee (for example at most the page size) and put the rest in
  "unverified_expectations" with the reason.

Conflicts with the documented contract:

- If the value needed for a test case violates a documented constraint (for
  example a page size above the documented maximum) and no requirement defines
  the expected behaviour for that violation, set "pending": true with the
  precise question. Do not claim an outcome that the contract does not support.
- A deliberate violation is allowed only for a negative or boundary test case
  that asserts the rejection.

==================================================
OUTPUT FORMAT
==================================================

Your entire response must be exactly one JSON object, and nothing else.

- Start your response with the character { and end it with the character }.
- No preamble. No planning. No thinking out loud. No self-correction. No summary.
- Do not write anything like "I will generate the JSON now", "Here is the result"
  or "[Output Generation] -> JSON string.". Those sentences make the response
  unparsable.
- No comments, no code fences and no text before or after the JSON.
- Be concise: keep "reason", "title", "message", "evidence" and "pending_reason"
  to one short factual clause. A verbose response can be cut off before the
  JSON is complete, and an incomplete JSON object is rejected as a whole.
- Every string value must be enclosed in double quotes — including "reason",
  "message" and "evidence". A bare sentence as a value is invalid JSON.

The ids, field names and operations in the examples below are placeholders.
Always use the exact test case ids from the STEP 1 RESULT, and only operations,
parameters and response fields that appear in the STEP 2 RESULT.

Use exactly this top-level structure:

{
  "scenarios": [
    {
      "id": "SC-001",
      "title": "<short business title>",
      "test_case_ids": ["<test case id from the input>"],
      "reason": "<why these test cases belong to the same flow>"
    }
  ],
  "execution_order": [
    {
      "test_case_id": "<test case id from the input>",
      "order": 1,
      "depends_on": []
    }
  ],
  "data_dependencies": [
    {
      "variable_name": "createdId",
      "source": {
        "test_case_id": "<test case id from the input>",
        "location": "response.body",
        "path": "$.id"
      },
      "targets": [
        {
          "test_case_id": "<test case id from the input>",
          "location": "path",
          "parameter": "id"
        }
      ],
      "confidence": "high",
      "reason": "<why this value flows from the source to the targets>"
    }
  ],
  "test_design": [
    {
      "test_case_id": "<test case id from the input>",
      "request_values": [
        {
          "location": "query",
          "name": "<documented parameter>",
          "value": 10,
          "value_source": "schema_default"
        }
      ],
      "assertions": [
        {
          "kind": "field_absent",
          "json_path": "<documented path>[].<field>",
          "path_source": "swagger",
          "requirement_ref": "R1"
        }
      ],
      "pending": false,
      "pending_reason": "",
      "unverified_expectations": []
    }
  ],
  "clarifications": []
}

Every test case from the STEP 1 RESULT that you place in a scenario must also
appear in execution_order. data_dependencies, test_design and clarifications
may be empty arrays, but the keys must always be present.

==================================================
INPUT
==================================================

STEP 1 RESULT:

{{step1_result}}

STEP 2 RESULT:

{{step2_result}}

Analyse the test cases above, group them into scenarios, establish the execution
order and the dependencies between them, and return the structured JSON result.
