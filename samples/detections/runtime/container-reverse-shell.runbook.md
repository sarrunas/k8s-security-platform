# ContainerReverseShellCommand (TET-RT-005)

## What fired

Tetragon reported a process start in a pod whose arguments match a reverse or bind shell pattern: `/dev/tcp`
redirection, interactive `bash -i`, `nc -e`, `socat exec:` or a socket+pty one-liner. The alert labels carry the pod,
the binary and the full arguments.

## Triage

1. Process tree around the event:

   ```logsql
   {source="tetragon"} namespace:="<ns>" pod:="<pod>" event_type:="process_exec" | fields _time, binary, args, parent_binary, parent_args, in_init_tree, uid | sort by (_time)
   ```

   `in_init_tree:="false"` means the process was injected through `exec`; `true` means the application itself (or
   something it spawned) ran the command, which points at remote code execution in the workload.
2. Outbound connections of the pod:

   ```logsql
   {source="tetragon"} namespace:="<ns>" pod:="<pod>" policy:="container-egress-connect" | fields _time, binary, dst_ip, dst_port
   ```
3. If it was an exec session, find the actor in the audit log (see the `K8sExecIntoPod` runbook).

## Known benign causes

- Security testing announced in advance.
- Entry point or health check scripts that use `/dev/tcp` for port checks; exclude the exact command line in the
  rule and add a test case for it.

## Response

1. Contain: apply a deny-all egress network policy to the pod (keeps it running for evidence) or scale the workload
   to zero when evidence is less important than stopping the activity.
2. Preserve: pod spec, container image digest, Tetragon events for the pod, application logs.
3. Eradicate: find the entry vector (vulnerable dependency, exposed admin interface, stolen credential), fix it and
   redeploy from a clean image. Rotate every secret that was mounted into the pod.
4. Add the destination address to the incident record and check all other pods for connections to it:

   ```logsql
   {source="tetragon"} policy:="container-egress-connect" dst_ip:="<ip>" | stats by (namespace, pod, binary) count() as hits
   ```
