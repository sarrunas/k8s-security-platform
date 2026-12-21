# Security controls and evidence

Each control below is enforced or produced automatically. The last column says where the evidence comes from,
so each control can be checked.

| Control | How it is enforced | Evidence |
|---|---|---|
| Changes are reviewed and tested before deployment | Protected `main`, merge requests only, pipeline must pass | Merge request history; pipeline results per merge request |
| Deployed state equals approved state | Argo CD sync with self-heal and prune | Application status and sync history in Argo CD |
| No secrets in source code | gitleaks blocks the merge; secrets exist only in the secret store or as SealedSecrets | Job report per pipeline; findings in DefectDojo |
| Code and configuration are scanned | Semgrep, Trivy and dependency scans block the merge | Job reports; DefectDojo findings with status and age |
| Accepted risks are documented and expire | Exceptions only in one file, with a reason and an end date | The file and its Git history |
| Vulnerabilities are tracked to closure | Reports re-imported into DefectDojo; fixed findings close automatically | DefectDojo product metrics |
| Running images are scanned | Trivy Operator scans what is deployed and exports on a schedule | DefectDojo; an alert when the export fails or is missing |
| Node packages are scanned | Daily agentless scan with an unprivileged account | DefectDojo; an alert when the scan fails or is missing |
| Nodes are patched | Daily unattended security updates; coordinated reboots in a night window | Scan results before and after; reboot events of the nodes |
| Images are traceable to a pipeline | Images are pushed only from the protected branch, scanned, signed, deployed by digest | Signature in the registry; digest in the platform repository |
| Workloads follow baseline rules | Eight admission policies (report-only today) and Pod Security Admission per namespace | Policy reports; namespace labels |
| Least privilege for automation | CI jobs have no cluster credentials; the node-buying job is limited by RBAC and an admission policy; import users are limited to one product | The role and policy manifests; `kubectl auth can-i --list` for each service account |
| Network access is denied by default | Default-deny policies per namespace with explicit allows; an admission policy reports namespaces without one | `kubectl get networkpolicy,ciliumnetworkpolicy -A`; refused flows in the log store |
| Administrative access is not exposed to the internet | No public inbound rules; tailnet proxies; an outbound tunnel for the single public endpoint | Cloud firewall rules; an external port scan |
| Secrets are stored and delivered centrally | OpenBao with a reader role per namespace; External Secrets syncs | Audit log of the secret store; status of the ExternalSecret objects |
| Access to secrets is logged and watched | Audit log of the secret store in the log pipeline, eleven rules on it | Log query by source; alert history |
| Administrative actions are logged | API audit log, node journal and auditd shipped to the log store | Log queries by source: `{source="k8s-audit"}`, `{source="journald"}`, `{source="auditd"}` |
| Secrets do not leak into logs | Audit policy keeps Secrets, ConfigMaps and token requests at metadata level | `{source="k8s-audit"} resource:="secrets" level:!="Metadata"` returns nothing |
| Runtime and network activity are monitored | Tetragon policies and Hubble flows exported to the log store | Log queries `{source="tetragon"}`, `{source="hubble"}` |
| Security events raise alerts | 97 rules, most of them evaluated every minute, routed on a separate security route | Rule inventory with tests; alert history |
| Detection logic is tested | Unit tests for log normalization; fixtures for every rule replayed in CI | Pipeline results of the platform and rule repositories |
| Tampering with the monitoring is detected | Rules on changes to detection rules, tracing policies, the collector, audit configuration and the audit device of the secret store | The rules `K8S-AUD-007`, `NODE-AUD-*`, `BAO-AUD-*` and their fixtures |
| The alerting pipeline itself is monitored | Heartbeat alert relayed to an external dead-man's switch | Ping history of the external check |
| Automated decisions are bounded and traceable | The AI analyst can close only benign verdicts above a threshold and below a severity limit; every run is stored | The decision function and its tests; the run record on each alert page |
| Data sent to third parties is minimized | Credentials are removed before alert context goes to the model API; one pod, one outside host | The redaction module and its tests; the worker's network policy |
| The control plane can be restored | Encrypted snapshots every six hours to another location; the node cannot decrypt them | Object storage listing; alerts on a failed or missing backup; restore test in the infrastructure repository |
| Incidents are reviewed | Blameless post-mortems with tracked actions | [postmortems/](postmortems/) |

## Known gaps

Controls a reviewer would ask for that are not in place yet:

- Enforcement of the admission policies, and verification of image signatures at admission.
- High availability of the control plane.
- Backup of the secret store's storage and of the hub's database.
- Per-person, short-lived credentials for the Kubernetes API instead of one administrator certificate, and a
  periodic access review.
- A written vulnerability SLA with reporting.
- A restore rehearsal of the control plane on real machines. The restore is tested against a local etcd only.
- An end-to-end test of the dead-man's switch.
- Detections on failed logins to n8n and on changed workflows. n8n writes no log a rule could read, so it is
  covered only by what its processes and connections do.
