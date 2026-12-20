# Architecture

![Platform architecture](diagrams/platform-light.png)

Dark version and SVG: [diagrams/](diagrams/).

## Layers

| Layer | What is there | Main point |
|---|---|---|
| Outside the cluster | Git hosting (primary and a read-only mirror), the model API, the on-call channel, the operator | Nothing outside is trusted with more than it needs: the mirror is read-only, the model API gets redacted text, the chat channel gets one-line summaries |
| Access and delivery | Tailnet proxies, one outbound tunnel, Argo CD, the CI runner, Renovate | Two ways in for people and events, one way in for change |
| Applications | Detection Hub (web, worker, database), the workflow engine used as notification relay, a demo application | Each in its own namespace with default-deny network policy |
| Detection pipeline | Vector, VictoriaLogs, vmalert, Alertmanager | Logs in one schema, rules as code, alerts on a separate security route |
| Nodes and control plane | Kubernetes API audit log, Tetragon, Cilium with Hubble, auditd with Laurel, systemd journal | Telemetry from the API, the kernel, the network and the host |
| Platform security services | Kyverno, OpenBao with External Secrets, Trivy Operator, Vuls, DefectDojo | Policy, secrets and vulnerability management as platform services |

## Trust boundaries

**Change.** The only path into the cluster is a merge request to a protected branch. The pipeline runs on a runner
inside the cluster, in job pods that have no service account token, no privilege escalation and a network policy
that blocks the cloud metadata endpoint. CI has no Kubernetes credentials at all: it produces artifacts and
reports, and Argo CD pulls the result from a read-only mirror.

**People.** There is no public ingress. Every user interface (Detection Hub, Grafana, DefectDojo) sits behind a
tailnet proxy. The Detection Hub has no login of its own: it takes the identity from the header the proxy sets,
accepts state-changing requests only from its own pages, and its network policy admits the proxy and nothing
else. SSH to the nodes is key-only and reachable over the tailnet only.

**The one public endpoint.** Webhooks for the workflow engine arrive through an outbound tunnel with a web
application firewall in front. Because that engine is reachable from the internet, it is kept away from the log
store by network policy. This is also why the AI triage does not run in it: see
[decisions](decisions.md#triage-logic-lives-in-the-hub-not-in-the-workflow-engine).

**The model.** One pod talks to the language model. It is the only holder of the API key, and its egress policy
names the database, the log store, the rule engine and a single outside host. The model has two tools and both
are read-only or advisory. See [ai-triage.md](ai-triage.md).

**Secrets.** Applications read secrets from OpenBao through External Secrets, each namespace with its own
Kubernetes-authenticated reader role limited to its own path. Bootstrap secrets are Sealed Secrets. Values are
entered without echo and never pass through a chat, a ticket or a shell history.

**Logs.** The audit policy keeps Secrets, ConfigMaps and token requests at metadata level, so secret values do
not reach the log store. Log content is treated as text written by whoever caused the event, including an
attacker: it is escaped on display and marked as data when a model reads it.

## What observes what

| Question | Source |
|---|---|
| Who did what through the Kubernetes API | API server audit log |
| What ran inside a container, what it wrote, what it loaded into the kernel | Tetragon |
| Who talked to whom, what was refused, which names were resolved | Hubble |
| What a person did in a shell on a node | auditd, journald |
| Who read which secret | OpenBao audit log |
| What an application refused or rejected | The application's own security events |
| Is the monitoring itself being switched off | Rules on the audit log and on the secret store, plus a heartbeat to an external dead-man's switch |

## Data flows worth knowing

1. **Code to cluster.** Merge request, pipeline gates, merge, push mirror, Argo CD sync. Images are built in the
   application pipeline, scanned, signed and then referenced by digest in the platform repository.
   Details: [devsecops.md](devsecops.md).
2. **Event to alert.** Six sources, one collector, one schema, rules evaluated every minute, alerts routed by
   category. Details: [detection-engineering.md](detection-engineering.md).
3. **Alert to decision.** Webhook into the hub, one triage run per burst, bounded log queries, verdict, coded
   decision, a person for everything that is not clearly harmless. Details: [ai-triage.md](ai-triage.md).
