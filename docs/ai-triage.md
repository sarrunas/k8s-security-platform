# AI alert triage

![Life of an alert](diagrams/alert-triage-light.png)

## The problem

Most alerts on this platform are settled by reading a few more log lines: who else did the same, what ran just
before, whether a deployment happened. That is reading and judgement, it is the same every time, and one person
reads all alerts.

## Design

Alertmanager posts security alerts to the **Detection Hub**, a small web application (FastAPI, PostgreSQL,
server-rendered pages) written for this platform. A separate worker process collects alerts of the same rule into
a burst and gives the burst to a language model through the Anthropic Messages API. The model can call two tools:
`query_logs`, a bounded read-only query on the log store, and `submit_verdict`. The hub then applies a rule
written in code to decide whether the alerts are closed or left for a person. The alert page shows everything the
model did.

## Guardrails

Most of the design is limits on the model: what it can reach, what it can change, and what a wrong answer can cost.

| Risk | What limits it |
|---|---|
| The model closes something that matters | The model cannot close anything. It returns `benign`, `suspicious` or `malicious` with a confidence. Code closes alerts only when the verdict is `benign`, the confidence is at or above a threshold, and no alert of the burst is above a severity limit. Critical alerts are never closed automatically. [The function](../samples/ai-triage/verdict_and_decision.py) is a few lines long. |
| Prompt injection through logs | Log content is written by whoever caused the event: a user agent, a command line, a path. The prompt says so, tool results are passed as data, and the answer is accepted only through a validated schema. The most a hostile log line can achieve is a wrong verdict, and the rule above bounds what a wrong verdict can do. |
| The model changes something | It has no tool that changes anything. The query tool is read-only by construction: time range, row count and query count are enforced outside the query text and cannot be widened by it. |
| Secrets leave the cluster | Alert fields and query results pass through [a redaction step](../samples/ai-triage/redact.py) before they are sent: tokens, keys, passwords in addresses and in assignments, at any depth of a nested value, and any value under a field name that says it is a credential. The stored alert keeps the original. |
| The API key leaks or is misused | Only the worker pod has it, from the secret store. The web process, which parses outside input and serves people, does not. [The worker's network policy](../samples/ai-triage/worker-egress-networkpolicy.yaml) allows the database, the log store, the rule engine and one outside host name, and answers DNS only for those names, so a lookup cannot carry data out. |
| An alert storm becomes a bill | One run per burst, a cheaper model unless an alert is critical, a hard limit on queries and turns per run, and a daily run limit. |
| The model or the API is down | Every failure ends as "escalated": the alerts stay open and a person looks. |
| Nobody can tell why an alert was closed | Each run stores its queries, the stated purpose of each query, the row counts, the verdict, the evidence, the model, the tokens and the cost. Closing can be undone on the alert page. |

Limits per run: 8 queries, 50 rows per query, a window of 24 hours before and 1 hour after the alert, 12 turns.

## Why not in the workflow engine

The platform already runs n8n, and an agent loop there would have been quicker to build. It was rejected:

- n8n is the one component reachable from the internet, and it is kept away from the log store by network policy
  for that reason. Triage needs the log store.
- Prompts and log excerpts would sit in its execution history.
- The decision rule, the redaction and the limits are security controls. They belong in code with tests, in a
  repository with merge requests.

## What it looks like

![Alert list of the Detection Hub: counters, filters on every field, and for each alert the rule title, where it happened, the verdict and the state](screenshots/detection-hub-list.png)

![Alert page of the Detection Hub: the verdict and its evidence, each query that led to it, the decision and the cost of the run](screenshots/detection-hub-alert.png)

*The alert page shows a triage run as it happened in the cluster: the text and the queries are the model's own, with addresses and the account name replaced. The other alerts in the list are sample data, built from the titles, IDs and techniques of the real rules, and the pictures were taken from a local run of the application.*

The list is the working view. Each alert is shown by the title of its rule, with the rule ID, the ATT&CK technique
and the stable alert name under it. Alerts can be filtered by severity, detection, category, tactic, technique,
node, namespace, pod, verdict, outcome and status, and the filters are kept in the address, so a filtered view can
be bookmarked or sent to someone. The page of one alert answers, in this order: what the analyst
concluded, how it got there (each query with the reason for it and the number of rows it returned), what it
suggests changing in the rule (when it suggests anything), what the rule looks for, and what happened to the alert since.

The interface is server-rendered HTML with a few lines of htmx. The theme switch is a form and a cookie, so the
content security policy can forbid inline scripts and styles without exceptions.

## Measured so far

The numbers are small.

- **First real run in the cluster.** A test binary executed from `/tmp` on a worker node. Verdict `suspicious`,
  confidence 0.60, escalated. 5 queries, 16 seconds, about 86,000 input and 3,200 output tokens, about one US
  cent on the small model. Correct: without knowing it was a test, a program started from a temp directory in an
  SSH session is suspicious.
- **What the first run taught.** The model had guessed a field name from the schema description and one query
  returned nothing. It also had no way to know which activity is routine on this platform. Both were fixed in the
  prompt: a hint on the field, and a short list of operator notes (who deploys, which jobs rewrite what, when
  nodes reboot, how tests are named).
- **The run in the picture above.** I opened an exec into a demo pod as a detection test. The model recognised the
  test, and still returned `suspicious` at 0.60, because seconds earlier the same identity had listed the
  sealed-secrets key from a second client that it could not place on any node. 8 queries, one of them rejected by
  the bounds of the query tool, 18 seconds, about 123,000 input and 3,800 output tokens, 1.4 US cents. A person had
  to confirm it, which is the intended outcome.
- **Tuning the threshold.** The first `benign` verdicts arrived with confidence 0.85, under the threshold of 0.9
  set at the start, and were left open for a person. The threshold was then lowered to 0.85. It is one number in
  the configuration, and every run it affects can be read afterwards.
- **Tests.** 166 automated tests of the hub run in the pipeline, among them the decision rule, the redaction
  and the bounds of the query tool. A further 19 need a real PostgreSQL or VictoriaLogs and are skipped there. Separately, an end-to-end run with a real PostgreSQL, a real VictoriaLogs and a stand-in for the
  model API: six alerts became one run, two queries, one verdict and six closed alerts, and nothing that was
  sent contained a credential.

## What it cannot do yet

- **Accuracy is not measured.** There is no evaluation set. The plan is to build one from the 199 rule fixtures:
  cases that must fire as true positives, benign look-alikes as the negatives.
- **Bursts are per rule.** Three different rules firing for one cause are three runs.
- **Cost per run is higher than it needs to be.** Input tokens dominate, and prompt caching is not used yet.
- **The on-call channel still gets every alert directly.** Escalation through the hub replaces that route only
  after the verdicts have been watched for longer.
- **Operator notes are a prompt, not a control.** They make verdicts better. Nothing depends on the model
  following them.

## Next uses of the same pattern

The pattern (bounded tools, a schema for the answer, a coded decision, everything kept) is not specific to
alerts. Two candidates are on hold until the triage has an evaluation set: an advisory comment on merge requests,
and triage of scanner findings in DefectDojo. In both, the model would again advise and code or a person would
decide.
