# Samples

Real files from the private repositories, unchanged except for placeholders in place of names and addresses.
They are here to show how things are written, not to be a working whole.

| File | What it shows |
|---|---|
| `detections/kubernetes/k8s-security-tooling-tampered.*` | A rule on the Kubernetes audit log with a narrow, tested exclusion. The story behind it is in [detection-engineering.md](../docs/detection-engineering.md#a-false-positive-from-start-to-finish) |
| `detections/runtime/container-reverse-shell.*` | A rule on Tetragon process events, its fixtures and its runbook |
| `detections/linux/node-cluster-credentials-read-in-session.*` | A rule on auditd events of the nodes: a logged-in person reading cluster credentials |
| `admission-policy/require-default-deny-networkpolicy.yaml` | A Kyverno policy that reports namespaces without a default-deny network policy |
| `runtime-policy/container-file-write.yaml` | A Tetragon tracing policy: writes to system paths from containers |
| `ci/image-scan-and-sign.yml` | The two release jobs of the shared CI template: image scan with SBOM, and cosign signing of the scanned digest |
| `ai-triage/verdict_and_decision.py` | The two tools the model gets, the schema its verdict must pass, and the function that decides what happens |
| `ai-triage/redact.py` | What is removed from alert context before it leaves the cluster |
| `ai-triage/worker-egress-networkpolicy.yaml` | What the one pod that talks to the model may reach |

Each `*.rule.yaml` has a `*.test.yaml` next to it. A case lists events as they are stored in the log store and the
alerts they must produce; an empty `expect` means the rule must stay silent.
