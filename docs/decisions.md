# Decisions

The private repositories keep a decision record for each of these. This page is the short version: what was
chosen, what was rejected, and what the choice costs.

## Platform

### Upstream Kubernetes on plain machines
**Chosen:** kubeadm, one control plane and three workers, Cilium without kube-proxy.
**Rejected:** a managed service (the control plane is not accessible: no audit policy, no static pods, no etcd)
and k3s (diverges from upstream in the areas this project is about).
**Cost:** the control plane is mine to back up, patch and restore.

### Git is the only way to change the cluster
**Chosen:** Argo CD pulls from a read-only mirror; merge requests only; scanners block the merge.
**Rejected:** applying from CI (the pipeline would hold cluster-admin credentials) and scanners in report-only
mode (right for rolling scanning out over many old repositories, wrong for a new one).
**Cost:** an emergency fix is also a merge request.

### No public ingress
**Chosen:** a tailnet for people, with one small proxy per internal interface; an outbound tunnel for the single
public webhook endpoint.
**Rejected:** an ingress controller with authentication in front of everything (one misconfigured route exposes an
admin interface) and a bastion or classic VPN (a listener on the internet, network-wide access after one login).
**Cost:** every new interface needs its own proxy and tag.

### One stack for metrics, logs and rules
**Chosen:** VictoriaMetrics and VictoriaLogs with one rule engine for both, Vector for collection.
**Rejected:** the Elastic stack (richest for security analytics, but its memory footprint needs a dedicated node)
and Prometheus with Loki (two rule engines, two query languages).
**Cost:** no case management out of the box, which is one reason the Detection Hub exists.

### Secrets: sealed first, then a secret store
**Chosen:** Sealed Secrets for the first dozen secrets, later OpenBao with External Secrets once rotation, an
audit trail and per-namespace access became worth a stateful, security-critical service.
**Cost:** the secret store has to be configured, monitored, unsealed and backed up like any other critical system.

### Notifications through one relay
**Chosen:** components post to a webhook of the workflow engine; the chat credential exists only there.
**Rejected:** a chat integration per component (more credentials to store and rotate, formatting duplicated).

## Delivery

### The image is assembled, not built
**Chosen:** dependencies are installed from hashes inside the base image, packed into one reproducible layer, and
appended to a digest-pinned base image. No builder runs.
**Rejected:** relaxing the runner for a rootless builder (every project on the runner would get the weaker
profile), an unmaintained builder, and a separate privileged build runner.
**Cost:** it works for interpreted services with one layer. A compiled service needs something else.

### Detections in their own repository
**Chosen:** rules, fixtures, test harness and runbooks live apart from the platform; the platform only points at
them and owns the log pipeline.
**Rejected:** rules next to the manifests (every rule change would run the platform pipeline, and rules could not
be reviewed on their own).
**Cost:** the log schema becomes a contract between two repositories and has to be written down.

## Infrastructure

### What infrastructure as code owns
**Chosen:** OpenTofu owns the static base only. Workers belong to the job that buys them, volumes to the CSI
driver.
**Rejected:** declaring workers (capacity appears unpredictably, a declarative apply would fail most of the time,
and it would need a write token outside the cluster).

### Backups the node cannot read
**Chosen:** asymmetric encryption with the private key offline; a host timer.
**Rejected:** a CronJob (needs a pod that mounts the cluster CA keys and depends on the scheduler being healthy)
and a password on the node (whoever reads the node reads every backup).
**Cost:** losing the offline key loses the backups.

### Automatic reboots, control plane included
**Chosen:** unattended security updates, kured for drained reboots in a night window.
**Rejected:** rebooting by hand after a notification. A pending kernel fix that waits for a person waits too
long.
**Cost:** a few minutes without the Kubernetes API on some nights, while there is one control plane node.

## Detection Hub

### Pages rendered by the server
**Chosen:** server templates with a small library for partial updates; every page works as a plain link or form;
a strict content security policy; nothing loaded from another host.
**Rejected:** a single-page application with a JSON API (a second build and dependency tree, escaping moved to the
browser, for an interface of two pages) and dashboards on the alert data (no actions, no history of decisions).

### Triage logic lives in the hub, not in the workflow engine
**Chosen:** a worker process of the hub calls the model API directly.
**Rejected:** an agent loop in the workflow engine. It is reachable from the internet and kept away from the log
store on purpose, prompts and log excerpts would stay in its execution history, and the decision rule, the
redaction and the limits are controls that belong in tested code.

### The model gives a verdict, code decides
**Chosen:** a bounded read-only query tool, a verdict through a schema, and a closing rule in code.
**Rejected:** verdict only with a person closing everything (no time saved on what is plainly harmless) and fixed
queries per rule without a tool (cheaper, but the follow-up question that settles a case is rarely the same
twice).
**Cost:** alert fields and log rows leave the cluster for the model API, after redaction.
