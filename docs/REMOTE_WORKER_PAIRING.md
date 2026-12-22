# WORLD CORE X — Remote Worker Pairing

Status: implementation guide for the opt-in mutual-TLS worker transport. A configured
worker is not considered reachable until its authenticated heartbeat succeeds.

## Security model

- Both devices must be on a network the operator controls. Do not expose the worker
  port to the public internet.
- The worker binds to loopback by default. Use a LAN interface or `0.0.0.0` only
  when remote access is intentionally required and the network firewall restricts
  the port to the controller device.
- Use a private CA and separate server/client certificates. The CA private key
  stays offline; never copy it to either device.
- Provision the same random `WORLDCORE_WORKER_SECRET` to both devices through a
  secure channel. Never commit it, put it in a command-line argument, or log it.
- The server certificate SAN must match the controller's `server_hostname`.
- Only capabilities registered by the worker are accepted. No source code, shell
  commands, package installation, or arbitrary Python payloads are supported.

## Worker device

Install the project in its Python environment and provision:
- worker server certificate and private key;
- CA certificate used to validate the controller client certificate;
- the shared worker secret in the environment.

Start the worker on the private LAN. Example (replace the address and paths):

```sh
export WORLDCORE_WORKER_SECRET='(securely provisioned random value, at least 32 bytes)'
worldcore-compute-worker \
  --node-id tablet-worker-01 \
  --host 0.0.0.0 --port 9443 \
  --cert /secure/worker.crt --key /secure/worker.key --ca /secure/ca.crt \
  --capability sha256 --capability batch_sha256 \
  --max-workers 1 --max-pending 2
```

The worker's default bind address is `127.0.0.1`; keep that default when remote
access is not required. The example uses one worker thread as a conservative starting
point for a constrained Android device. Increase limits only after measuring physical
RAM, CPU temperature, sustained throughput, and battery impact.

## Controller device

Create a client TLS context with the controller's client certificate/private key and
the CA certificate. Then probe the worker before registering it with AI CORE ONE:

```python
import asyncio
import os

from worldcore.ai.core_one import AICoreOne
from worldcore.ai.network_worker import (
    RemoteWorkerClient,
    build_client_ssl_context,
)

worker_id = "tablet-worker-01"
secret = os.environ["WORLDCORE_WORKER_SECRET"].encode("utf-8")
tls = build_client_ssl_context(
    "/secure/ca.crt",
    "/secure/controller.crt",
    "/secure/controller.key",
)
client = RemoteWorkerClient(
    node_id=worker_id,
    node_secret=secret,
    ssl_context=tls,
    server_hostname="tablet-worker.local",
    timeout=10,
)

async def main():
    status = await client.probe("192.168.1.50", 9443)
    print(status)  # authenticated capabilities and worker capacity

    core = AICoreOne(max_workers=2, max_pending=4)
    node = core.create_virtual_node(
        host_id="tablet-host",
        node_id=worker_id,
        capabilities=tuple(status["capabilities"]),
        max_workers=1,
        max_pending=2,
    )
    core.register_remote_worker(
        node.node_id, client, host="192.168.1.50", port=9443
    )
    receipt, future = core.submit(
        "sha256", {"data_hex": b"worldcore".hex()}, node_id=node.node_id
    )
    print(receipt)
    print(future.result(timeout=15))
    core.shutdown()

asyncio.run(main())
```

Run `probe` again after network changes or a worker restart. A successful probe
proves authenticated reachability at that moment; it does not reserve capacity or
guarantee future availability. Task execution remains bounded by controller and
worker limits. Network loss or timeout is reported as a failed task; automatic replay
is deliberately not performed because a remote handler may have completed before
the connection failed.

## Controller-side lifecycle tracking

After constructing the `RemoteWorkerClient`, use the registry to require an
authenticated heartbeat before treating the device as online:

```python
from worldcore.ai.remote_worker_registry import RemoteWorkerRegistry

registry = RemoteWorkerRegistry(stale_after=30)
status = await registry.enroll(
    worker_id,
    client,
    host="192.168.1.50",
    port=9443,
    required_capabilities=["sha256"],
)
print(status.state)  # online only after a successful authenticated probe

# Periodically refresh explicitly enrolled devices:
status = await registry.refresh(worker_id)
print(registry.snapshot())
```

The registry distinguishes `online`, `stale`, and `offline`. A stale record
means its last authenticated heartbeat exceeded the configured age; an offline
record means the latest refresh failed. A later successful refresh restores online
state. The registry is process-local and intentionally does not persist credentials
or automatically replay failed compute tasks.

## Current limitations

- The CLI starts a worker; controller pairing is currently exposed through the
  Python API rather than a dedicated interactive pairing command.
- Worker heartbeats report node identity, registered capabilities, and configured
  capacity. They do not claim measured CPU/RAM availability.
- The current worker remembers request nonces in process memory. Restarting a worker
  clears that replay cache; transport authentication and fresh timestamps remain
  required.
- Multi-device performance, certificate provisioning, firewall behavior, and
  Android background-process reliability must be validated on the actual devices.
