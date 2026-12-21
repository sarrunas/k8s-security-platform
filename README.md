# k8s-security-platform

A self-hosted Kubernetes platform built to practise security engineering end to end: a DevSecOps delivery
pipeline, detection-as-code over six telemetry sources, and an AI analyst that triages the alerts under rules
written in code.

It runs on four cloud servers (kubeadm, one control plane and three workers), and everything on it is deployed
from Git through merge requests.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/platform-dark.png">
  <img src="docs/diagrams/platform-light.png" alt="Architecture of the platform: sources outside the cluster, access and delivery, applications, the detection pipeline, the nodes, and the platform security services">
</picture>

## What this repository is

This is the public description of a private project: the architecture, the decisions behind it, measured results
and a selection of real source files. The full source lives in five private repositories (platform, infrastructure,
detection rules, the Detection Hub application, and a demo application with the shared CI template). I am happy
to walk through any of them in a conversation.

Names, addresses and account identifiers are replaced with placeholders. Nothing here is a turnkey installer.

## The three parts

### 1. DevSecOps: every change goes through gates

- **One way in.** Protected `main`, merge requests only, pipeline must pass. Argo CD applies what is in Git and
  reverts manual drift. Nobody deploys with `kubectl`.
- **Platform pipeline, 11 jobs.** gitleaks, Semgrep, Trivy config scan and shellcheck block the merge. So do tests
  of the things that usually have none: the log pipeline transforms, the admission policies, the secret store
  configuration and the scanner export jobs.
- **Application pipeline, 10 jobs, as a shared template.** Lint, tests, SAST, secret scan, dependency scan, image
  scan with SBOM, and a cosign signature that only a scanned image gets. Images are assembled without a privileged
  builder and deployed by digest.
- **Findings have one home.** The platform pipeline, the in-cluster image scanner (Trivy Operator) and the daily
  node OS scan (Vuls) report into DefectDojo, deduplicated and closed automatically when fixed.
- **Platform controls.** Admission policies (Kyverno), default-deny network policies (Cilium), secrets from OpenBao
  through External Secrets, automatic dependency updates (Renovate), unattended patching with coordinated reboots,
  encrypted off-site control plane backups with a restore test in the repository.

Details: [docs/devsecops.md](docs/devsecops.md)

### 2. Detection engineering: rules as code, tested against a real log store

| | |
|---|---|
| Log sources | 6: Kubernetes API audit, Tetragon (eBPF), Cilium Hubble, Linux auditd, systemd journal, container logs (applications, PostgreSQL, OpenBao audit) |
| Rules | 53, each with a rule ID, severity and ATT&CK mapping |
| ATT&CK coverage | 12 tactics, 36 techniques ([coverage table](docs/coverage.md), [Navigator layer](docs/attack-navigator-layer.json)) |
| Test fixtures | 199 cases: 103 that must fire, 96 that must stay silent |
| Deployment | a merge to `main` of the rule repository |

Every rule is replayed in CI against a throwaway VictoriaLogs with its fixtures, the same way the rule engine
evaluates it in production. A rule without a case that fires and a case that stays silent does not merge.
Allow-list entries are tested too: each exclusion has a benign look-alike that must stay silent and a near miss
that must still fire.

Details: [docs/detection-engineering.md](docs/detection-engineering.md)

### 3. AI: an analyst with two tools and no authority

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/alert-triage-dark.png">
  <img src="docs/diagrams/alert-triage-light.png" alt="Life of an alert: log sources, Vector, VictoriaLogs, vmalert, Alertmanager, Detection Hub, triage worker, model API, analyst">
</picture>

Alerts land in the **Detection Hub**, a small application I wrote for this platform. A worker gives each burst of
alerts to a language model that can do exactly two things: run a bounded, read-only query on the log store, and
submit a verdict.

- **The model gives a verdict. Code decides.** Alerts are closed only on a `benign` verdict above a confidence
  threshold and below a severity limit. Everything else, including every failure, goes to a person.
- **Logs are attacker-controlled text.** Tool results are marked as data, the verdict must pass a schema, and the
  worst a hostile log line can achieve is a wrong verdict on an alert that was allowed to be closed automatically.
- **Least privilege for the model path.** Only the worker holds the API key. Its network policy allows the
  database, the log store and one outside host name.
- **Credentials are removed** from everything before it leaves the cluster.
- **Every run is kept**: the queries, the reasoning before each query, the verdict, tokens and cost.
- **Built to be read by a person.** Rule titles in plain words, filters on every field, a light and a dark
  theme, no JavaScript framework and a strict content security policy.

First run on a real alert in the cluster: 5 queries, 16 seconds, about one US cent, verdict `suspicious` at 0.60,
escalated. That was the right outcome for a test binary executed from `/tmp`.

Details: [docs/ai-triage.md](docs/ai-triage.md)

![Alert list of the Detection Hub: counters, filters on every field, and for each alert the rule title, where it happened, the verdict and the state](docs/screenshots/detection-hub-list.png)

![Alert page of the Detection Hub: the verdict and its evidence, each query that led to it, the decision and the cost of the run](docs/screenshots/detection-hub-alert.png)

*Alert list and alert page of the Detection Hub. The alert page shows a triage run as it happened in the cluster: the text and the queries are the model's own, with addresses and the account name replaced. The other alerts in the list are sample data, built from the titles, IDs and techniques of the real rules, and the pictures were taken from a local run of the application.*

## What is in this repository

| Path | Content |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Layers, trust boundaries, what is exposed and what is not |
| [docs/devsecops.md](docs/devsecops.md) | Change flow, pipeline gates, supply chain, vulnerability management, secrets, policy |
| [docs/detection-engineering.md](docs/detection-engineering.md) | Log sources and schema, anatomy of a rule, testing, tuning, a false positive from start to finish |
| [docs/ai-triage.md](docs/ai-triage.md) | Design of the triage, its guardrails, what it costs, what it cannot do yet |
| [docs/infrastructure.md](docs/infrastructure.md) | Servers, infrastructure as code, backups, patching |
| [docs/security-controls.md](docs/security-controls.md) | Each control, how it is enforced and where the evidence comes from |
| [docs/decisions.md](docs/decisions.md) | The main decisions: what was chosen, what was rejected, what it costs |
| [docs/postmortems/](docs/postmortems/) | A blameless post-mortem of a change that went wrong |
| [docs/coverage.md](docs/coverage.md) | All 53 rules with source, severity and ATT&CK technique |
| [docs/diagrams/](docs/diagrams/) | The diagrams as PNG and SVG, light and dark, with their sources |
| [samples/](samples/) | Real files from the private repositories: three detections with tests, an admission policy, a runtime policy, pipeline jobs, the triage decision code |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/delivery-dark.png">
  <img src="docs/diagrams/delivery-light.png" alt="From a merge request to a signed image running in the cluster">
</picture>

## Stack

| Area | Tools |
|---|---|
| Cluster | kubeadm on Ubuntu, Cilium, Argo CD (app of apps), CloudNativePG |
| Infrastructure as code | OpenTofu, Ansible |
| CI/CD | GitLab CI on a runner inside the cluster, Renovate |
| Scanning | gitleaks, Semgrep, Trivy, shellcheck, Trivy Operator, Vuls, DefectDojo |
| Supply chain | hash-pinned dependencies, image built without a daemon, SBOM, cosign |
| Policy and secrets | Kyverno, Pod Security Admission, Cilium network policies, OpenBao, External Secrets, Sealed Secrets |
| Telemetry | Kubernetes audit log, Tetragon, Hubble, auditd with Laurel, journald, Vector |
| Detection | VictoriaLogs, vmalert (LogsQL rules), Alertmanager, MITRE ATT&CK mapping |
| AI | Anthropic Messages API with tool use, FastAPI, PostgreSQL |
| Access | Tailscale for people, an outbound tunnel for the one public webhook endpoint |

## Status

Running in the cluster today: everything described above.

Known limits, stated plainly:

- One control plane node. Backups and a restore runbook exist, high availability does not.
- The admission policies run in report-only mode while their reports are reviewed. They do not reject yet.
- Images are signed, but the signature is not yet verified at admission.
- The application pipeline template has the findings upload job, but the import into DefectDojo is switched on for
  the platform repository only so far.
- The AI triage has run on a small number of real alerts. There is no evaluation set yet, so its accuracy is not
  measured.
- Security alerts still reach the on-call channel directly, in parallel to the hub, until the triage has been
  watched for longer.

Next:

- An evaluation set for the triage, built from the existing rule fixtures.
- Signature verification at admission, then enforcing the admission policies.
- Scheduled DAST against a deliberately vulnerable application, with the findings feeding the detections (a purple
  loop).
- Audit logs of the services around the cluster (cloud provider, Git hosting, VPN).
- AI-prepared remediation merge requests for scanner findings.

## About

Built and operated by one person, in spare time, to learn by doing and to have something concrete to discuss.
Questions and criticism are welcome through the issues of this repository.
