# Detection engineering

Detection rules are code: one file per rule, fixtures that prove when it fires and when it stays silent, an
ATT&CK mapping in its labels, and one way into the cluster, a merge request.

| | |
|---|---|
| Rules | 97 (54 critical, 43 warning) |
| Fixture cases | 346: 173 must fire, 173 must stay silent |
| ATT&CK | 12 tactics, 50 techniques |
| Full list | [coverage.md](coverage.md), [Navigator layer](attack-navigator-layer.json) |

## Sources

One pipeline covers the Kubernetes API, the kernel, the network, the hosts, the secret store and the
applications.

| Source | What it sees | Rule area | Rules |
|---|---|---|---|
| Kubernetes API audit log | Who did what to which object | `kubernetes` | 24 |
| Tetragon (eBPF) | Process starts in containers and on the nodes, writes to system paths, kernel module loads, ptrace | `runtime` | 20 |
| Cilium Hubble | Flows, refused connections, DNS queries | `network` | 8 |
| auditd (as JSON through Laurel) and systemd journal | Shell sessions on the nodes, changes to accounts, sudoers, cron, SSH access, units, audit configuration | `linux` | 19 |
| OpenBao audit log | Logins, secret reads, policy and auth changes, sealing | `secrets` | 12 |
| Container logs | Reverse proxy access logs, security events of the services, PostgreSQL | `web`, `application`, `database` | 10 |
| The sources themselves | The audit log or the flow log going silent, a node that stopped sending Tetragon or journal events | `telemetry` | 4 |

## One schema

A collector (Vector) on every node normalizes all six sources into one set of fields before anything is stored.
The schema is a written contract between the platform, which owns the collection, and the rules, which may use
only the fields in it. Every transform has unit tests that run in the platform pipeline, so a parser change that
would silently blind a rule fails a merge request instead.

Two examples of what normalization buys:

- An audit event becomes `actor`, `verb`, `resource`, `namespace`, `object_name`, `code`, so a rule reads like the
  sentence it means.
- The audit policy keeps Secrets and token requests at metadata level, because a higher level would put secret
  values into the log store. The [controls document](security-controls.md) has the query that shows no such
  event arrives.

## Anatomy of a rule

[samples/detections/kubernetes/k8s-security-tooling-tampered.rule.yaml](../samples/detections/kubernetes/k8s-security-tooling-tampered.rule.yaml)
detects someone changing or deleting the detection rules, the tracing policies, the log collector or the alerting
components outside the GitOps controller: an attempt to blind the monitoring (T1562.001).

Conventions every rule follows:

- One rule per file, with a stable rule ID (`K8S-AUD-007`) that is never reused.
- Two names. The alert name (`K8sSecurityToolingTampered`) is an identifier: routing, silences, fixtures and
  runbooks refer to it, so it does not change. The `title` annotation (`Kubernetes Security Tooling Changed
  Outside GitOps`) is what a person reads in the alert list: platform first, title case, at most 70 characters,
  unique. The linter checks all of that, so a title can be reworded without touching anything that matches on
  the name.
- Required labels: `severity`, `category`, `tactic`, `mitre`, `rule_id`. The coverage table and the Navigator
  layer are generated from them, and the pipeline fails when they are out of date.
- The expression ends in a `stats by (...)`. The `by` fields become the alert's labels, so they are kept few.
- Thresholds are explicit filters on the result, not hidden in a time window.
- The description says why the event matters and what else it could be.
- Allow-lists live in the expression, and every exclusion has a fixture.

## Testing

A fixture file ([example](../samples/detections/kubernetes/k8s-security-tooling-tampered.test.yaml)) lists cases.
Each case is a handful of events as they are stored, and the alerts they must produce. An empty list means
silence.

The pipeline of the rule repository:

1. **Lint.** Layout, labels, unique names and IDs, runbooks belong to rules, generated coverage is current.
2. **Replay.** A throwaway VictoriaLogs is started. Each case is ingested into its own tenant, and the rule
   expression runs over the same time window the rule engine would use in production. The returned label sets
   are compared with the expectation. An unexpected extra alert fails the case.
3. **Load.** The rule engine itself loads all groups, which catches a broken template in an annotation.
4. **Secrets.** No credentials in the commit.

A rule must have at least one case that fires and one that stays silent. The silent cases are where tuning
happens: the benign look-alike goes there. Exclusions are checked the other way round too: for the 44 rules added
last, every exclusion was taken out in turn, and each time a fixture failed.

Fixtures are invented events, so they say nothing about noise. A second tool replays a new rule over the past days
of the cluster's own logs before the merge request and lists what the rule would have reported.

A merge to `main` is the deployment. There is no second approval step on purpose: tuning a noisy rule should cost
one merge request, or nobody will tune.

## A false positive from start to finish

This one happened on the day the Detection Hub went live.

**What happened.** A change to the monitoring configuration was merged. Forty critical alerts of
`K8sSecurityToolingTampered` arrived within a minute.

**Why.** The monitoring chart has a hook job that rewrites the chart's own alerting rules after every upgrade. It
runs under its own service account, not under the GitOps controller, so the rule did what it was written to do.

**The tempting fix** is to exclude that service account. That would also hide the same account deleting a
detection rule, which is what the rule exists to catch.

**The fix that was merged** excludes one actor, on one resource, for names with one prefix:

```
!(actor:="system:serviceaccount:monitoring:vmks-sync-job" resource:="vmrules" object_name:~"^vmks-rule-")
```

with three new fixture cases:

- the job patching one of the chart's own rules stays silent;
- the same job touching a detection rule (`det-` prefix) fires;
- another identity touching the chart's rules fires.

**Checking the test itself.** Two deliberately wrong versions of the exclusion were tried: one without the anchor
in the name pattern, one that excluded the actor alone. Each made a fixture fail, which shows the fixtures can catch a
wrong exclusion. The mutation is part of the review.

**What it changed elsewhere.** Forty alerts with one cause should be one piece of work, so the triage in the hub
analyses a burst once ([ai-triage.md](ai-triage.md)). And the lesson is in the rule's description, so the next
person who wonders why that exclusion exists does not have to find this page.

## Runtime and host policy

Rules can only match what the sensors report. Three Tetragon tracing policies define that for the kernel side:
writes to system paths from containers, outbound connections to public addresses, and kernel tampering (module
loads, ptrace). One is in [samples/runtime-policy](../samples/runtime-policy/container-file-write.yaml). On the hosts,
a deliberately small auditd rule set covers identity files, sudoers, cron, SSH access, systemd units, the
dynamic linker preload file, kernel modules and reads of cluster credentials by a logged-in person. The set stays
small because an unfiltered `execve` rule on a Kubernetes node records every container entry point and health
check.

## Runbooks

Three rules have a runbook so far
([example](../samples/detections/runtime/container-reverse-shell.runbook.md)); the coverage table shows which. The
template has four parts: what fired, triage, known benign causes, response.
