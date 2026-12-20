# Infrastructure

## Shape

| | |
|---|---|
| Servers | 4 virtual machines at a European cloud provider: one control plane, three workers |
| Kubernetes | Upstream, installed with kubeadm |
| Network | Private network between the nodes, Cilium as CNI without kube-proxy |
| Storage | Volumes through the provider's CSI driver; PostgreSQL through CloudNativePG. The workflow engine's database has continuous WAL archiving to object storage, the hub's database does not yet |
| Access | No public inbound rule for SSH or the Kubernetes API. Administration over a tailnet |

Upstream Kubernetes on plain machines was chosen over a managed service on purpose. A managed control plane hides
exactly the parts this project is about: the audit policy, the static pod manifests, etcd, the node operating
system.

## Who owns which resource

Infrastructure as code works when every resource has one owner.

| Resource | Owner |
|---|---|
| Network, subnet, firewall, SSH key, control plane server | OpenTofu |
| Worker servers | A job inside the cluster that buys a server when capacity of the wanted type appears, and joins it |
| Volumes | The CSI driver, from PersistentVolumeClaims |
| Host configuration (backup, patching, audit rules, scanner account) | Ansible roles |
| Everything inside the cluster | Argo CD, from Git |

The base was created by hand first and then adopted with `import` blocks. The code was written until the first
plan showed imports only: nothing to add, nothing to change, nothing to destroy.

The job that buys workers holds a cloud token and may create Kubernetes bootstrap tokens. That is a lot of power
for a CronJob, so it is limited twice: by RBAC, and by a `ValidatingAdmissionPolicy` that rejects any Secret it
tries to create that is not a bootstrap token.

## Control plane backup

A systemd timer on the control plane node runs every six hours. It takes an etcd snapshot and verifies it,
archives it together with the cluster PKI and configuration, encrypts the archive with age, and uploads it to
object storage in another location. Copies older than 14 days are removed.

- The node holds only the public half of the key. It can write backups and cannot read them. Whoever takes over
  the node does not get every past state of the cluster with it.
- It is a host timer and not a CronJob, because a backup should not depend on the scheduler and the registry
  being healthy.
- The repository has an end-to-end test with a real etcd, a local S3 server and a restore, and a runbook for
  restoring the control plane.
- An alert fires when a backup is missing or failed.

## Patching

1. Every node installs security updates daily with unattended upgrades. It does not reboot by itself.
2. When an update needs a reboot, kured drains the node, reboots it and uncordons it, one node at a time, between
   03:00 and 05:00. The control plane is included.
3. The container runtime and the Kubernetes packages are held back and upgraded deliberately.

Letting the package manager reboot nodes was rejected: it knows nothing about pods and could reboot several nodes
in the same minute.

## Node vulnerability scanning

Vuls scans every node once a day from a CronJob and imports the result into DefectDojo. The scan is agentless and
unprivileged: a dedicated account on each node with no sudo rights, a locked password, and one SSH key restricted
by source address. Mounting the node filesystem into a scanner pod on every node was the alternative. It needs
no credential, but it needs host path pods on every node including the control plane.

## Host audit

auditd rules are installed with Ansible and Laurel turns the events into JSON for the log pipeline. The rule set
is small and high-signal by decision. See [detection-engineering.md](detection-engineering.md#runtime-and-host-policy).
