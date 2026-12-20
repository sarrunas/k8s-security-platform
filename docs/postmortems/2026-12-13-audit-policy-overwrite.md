# Post-mortem: API server audit policy overwritten during a change

Date: 2026-12-13. Severity: low (no outage, no data loss). Status: resolved.

## Summary

While connecting the API server audit log to the new log pipeline, a prepared change step copied a new audit policy
to `/etc/kubernetes/audit/policy.yaml` on the control-plane node. Audit logging was already configured on that node,
so the step overwrote the policy in use, and there was no backup of it. The running API server was not affected,
because it reads the policy only at start-up. The original file was restored from a control-plane backup four
minutes later.

## Impact

- No change in behaviour: the API server kept running with the policy it had loaded at start-up.
- Latent risk for four minutes: the node had a pending reboot, and a restart of the API server in that window would
  have loaded a policy that had never been tested against a real API server. An invalid policy prevents the API
  server from starting, which on a single control-plane node means losing the Kubernetes API.
- A second latent risk was found during recovery: a `policy.yaml.bak` next to the file was an older version that
  logged Secrets at `RequestResponse` level. Restoring it would have written secret values into the audit log and,
  from there, into the log store.

## Timeline (UTC)

| Time | Event |
|---|---|
| 13:22 | Change step runs: creates directories, installs the new policy file, then runs the manifest edit script |
| 13:22 | The script refuses to continue: `--audit-policy-file already set` |
| 13:23 | Read-only inspection of the manifest, the running process arguments and the directories confirms that audit logging has been active for days and that the policy file was replaced |
| 13:24 | Comparison of the `.bak` file with the levels seen in the live audit log shows that the `.bak` file is not the policy in use |
| 13:25 | Original policy located in the control-plane backup taken three days earlier |
| 13:26 | Policy restored, size and SHA-256 compared with the backup copy |

## Root cause

The change procedure wrote to the node before checking its current state. The idempotency check existed, but it was
in the last step of the block instead of the first one, so the file copy ran before the check could stop the change.

Contributing factors:

- The assumption that audit logging was not configured came from the kubeadm `ClusterConfiguration`, which showed no
  API server arguments. Flags added directly to a static pod manifest do not appear there.
- An earlier change that enabled audit logging was not looked up before planning this one.
- No copy of the file was taken before replacing it.

## What went well

- The edit script refused to modify the manifest, so the API server was never restarted.
- The API server reads the policy only at start-up, which kept the mistake latent.
- A recent control-plane backup existed and contained the file.
- The stale `.bak` file was checked against observed behaviour before use instead of being restored blindly.

## Actions

| Action | Status |
|---|---|
| Order every control-plane change as: back up, inspect read-only, show a diff, then apply | Adopted |
| Make change scripts fail before their first write when the target state already exists | Adopted |
| Treat the static pod manifests and the running process arguments as the source of truth; record the same flags in the kubeadm configuration so the two agree | Open |
| Keep the audit policy in Git and deploy it from there | Open |
| Remove stale `.bak` files from `/etc/kubernetes` | Open |
| Schedule etcd and `/etc/kubernetes` backups instead of relying on a one-off backup | Open |
