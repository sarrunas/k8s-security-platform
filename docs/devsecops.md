# DevSecOps

![From a merge request to a signed image](diagrams/delivery-light.png)

## Change flow

1. A change is a merge request. `main` is protected in every repository.
2. The pipeline runs on a runner inside the cluster. A failed gate blocks the merge.
3. The merge is mirrored to a read-only copy. Argo CD reads that copy, applies it, prunes what was removed and
   reverts manual drift.
4. Renovate opens merge requests for chart and image updates in the platform repository, and they go through the
   same gates as a change made by a person.

CI never holds cluster credentials. A compromised pipeline can produce a bad artifact or a bad merge request, but
it cannot deploy.

## Platform pipeline

Eleven jobs. All but the upload block the merge.

| Job | What it checks |
|---|---|
| `gitleaks` | Secrets in the commits of the merge request |
| `semgrep` | Kubernetes misconfiguration and secret patterns |
| `trivy-config` | Infrastructure-as-code misconfiguration, HIGH and CRITICAL |
| `shellcheck` | Provisioning scripts |
| `vector-config-test` | The log pipeline: configuration and unit tests of every transform |
| `kyverno-policy-test` | Admission policies against test resources that must pass or fail, and against the workloads of the repository itself |
| `openbao-config-test` | The script that configures the secret store: policies, roles, reader namespaces |
| `vuls-scan-test`, `trivy-export-test` | The jobs that run the node scan and export scanner results to DefectDojo |
| `cp-rescale-test` | The job that resizes the control plane when capacity appears |
| `defectdojo-upload` | Sends the scan reports to DefectDojo from `main` |

I care most about the second half of that table. Glue code, policy and log parsing usually have no tests on a
platform, and they are the code that fails silently.

Accepted risks live in one file, one entry per finding and file, each with a written reason and an expiry date.
An expired exception fails the pipeline again.

## Application pipeline

A shared template; a service sets only its base image. Ten jobs:

| Stage | Job | Fails the pipeline when |
|---|---|---|
| verify | `lint`, `test` | ruff finds something, a unit or PostgreSQL integration test fails |
| | `sast` | Semgrep finds something (Python, OWASP Top Ten and secret rule sets) |
| | `secrets` | gitleaks finds a secret in the history |
| | `dependencies` | a dependency has a HIGH or CRITICAL vulnerability with a fix |
| build | `package` | dependencies do not install from their hashes, or the layer does not import |
| | `assemble` | the image cannot be pushed (default branch only) |
| release | `image-scan` | the image has a HIGH or CRITICAL vulnerability with a fix; also writes the SBOM |
| | `sign` | signing or the check of the signature fails |
| report | `defectdojo-upload` | never; reports are sent also when a gate failed |

How the template handles images:

- The image is assembled from a pinned base image and one layer, without a Docker daemon or a privileged pod.
  This keeps the CI namespace at the `baseline` Pod Security level.
- Merge requests never publish. Only the protected branch pushes an image, and only a scanned image is signed.
- The image is referred to by digest everywhere, from the moment it is pushed; the tag is for people.
- The signing key is a masked, protected CI variable and exists only on the protected branch. The signing job is
  in every pipeline of that branch and fails when the key is missing, so a deleted variable cannot turn signing
  off quietly.

The two release jobs are in [samples/ci](../samples/ci/image-scan-and-sign.yml).

## Vulnerability management

| Source | What it finds | How often |
|---|---|---|
| Pipeline scans | Secrets, code issues, misconfiguration, vulnerable dependencies and images | Every merge request |
| Trivy Operator | Vulnerabilities in the images that are actually running | Continuously, exported on a schedule |
| Vuls | Missing OS patches on the nodes, through a read-only account | Daily |

All three report into DefectDojo by re-import, so a finding keeps its identity across scans, and a fixed finding
closes itself. The import users are non-staff and limited to their own product. Alerts fire when a scan or an export
failed or did not happen in time, because a scanner that stopped reporting looks exactly like a clean system.
The upload job of the application template is in place, but its import is not switched on yet.

## Admission policy

Eight Kyverno policies: no privileged containers, no host namespaces, no host paths, no `latest` tag, images only
from approved registries, resource requests and limits, non-root, and a default-deny network policy in every
namespace. One is in [samples/admission-policy](../samples/admission-policy/require-default-deny-networkpolicy.yaml).

They run in report-only mode today. Enforcing comes after the reports have been reviewed and the remaining
violations are either fixed or written down as exceptions. Turning on enforcement first and finding out what
breaks second is how a policy engine gets switched off again.

## Secrets

- OpenBao (three replicas, Raft) holds application secrets. Each namespace that needs secrets has a reader
  role bound to its own service account and limited to its own path. External Secrets syncs them into the
  namespace.
- The secret store is configured by a job from a script in Git, and that script has tests.
- Sealed Secrets carry the few secrets needed before the secret store is up.
- The audit log of the secret store goes into the log pipeline and has eleven detection rules: root token use,
  policy changes outside the configuration job, reads by an identity that is not the sync controller, audit
  device changes, sealing and peer removal.

## Hardening of the delivery path

- CI job pods: dedicated namespace, no service account token, user namespaces, no privilege escalation, egress
  limited to DNS, public HTTP(S) and DefectDojo, cloud metadata endpoint blocked.
- The job that buys and joins worker nodes may create bootstrap tokens and nothing else. That is enforced by a
  `ValidatingAdmissionPolicy`, not only by RBAC.
- Chart versions are pinned in Git; images of platform jobs are pinned by digest.
- Dependencies of the Python services are pinned with hashes.
