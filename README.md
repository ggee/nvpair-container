# nvpair-container

An independent, unofficial headless container for
[NVIDIA Personal AI Router](https://github.com/NVIDIA/Personal-AI-Router).
It packages the checksum-verified **v1.2.0 Linux x64 service bundle**, a Python
supervisor, health checks, and a local pairing helper. Linux/amd64 only.

Ollama, models, GPU drivers, and a desktop UI are separate. Manage the cluster
from an existing PAIR desktop client. This project does not contain the WSL
manual-peer compatibility patch. Release images are published as
`ghcr.io/ggee/nvpair-container` on GitHub Container Registry.

## Build and run with existing Ollama

Ollama must already be healthy on host loopback `127.0.0.1:11434`. For a separate
Ollama container, publish its backend to that loopback address. PAIR uses host
networking and adopts the backend; its proxy is expected on 11435. Avoid running
another PAIR instance on the same host.

Before starting, restrict the following host-network listeners to loopback and
your trusted LAN: **TCP 11435, 14318–14323 and UDP 5353**. Block untrusted IPv4
and IPv6 sources. There are no firewall rules inside this image. Host networking
does not use Docker port mappings. Check for port conflicts before deployment.
Do not expose these listeners to the Internet.

```bash
cp .env.example .env
# Edit PAIR_NODE_NAME and PAIR_STATE_DIR for this host.
./build.sh
docker compose up -d
docker compose ps
docker exec --user=10002:10002 nvpair python3 /app/admin.py status
```

The node name shown in PAIR comes from the container hostname. For Compose, set
`PAIR_NODE_NAME=Tower-AI` in `.env`, then run `docker compose up -d` to recreate
the container with that hostname. Use a unique hostname with letters, numbers,
and hyphens. Keep the same state path to preserve identity and pairing. For
Unraid, edit `--hostname=PAIR-UNRAID` in **Advanced View → Extra Parameters** and
click **Apply**; changing the container's **Name** alone does not rename the node.

Docker creates a missing state directory automatically. The entrypoint starts as
root, sets only the state directory itself to owner `10002:10002` and mode `0700`,
then permanently switches to that UID/GID before starting PAIR. It clears
supplementary groups and uses a private umask. Existing identity files are not
rewritten or recursively re-owned. Bind-mount a dedicated local appdata directory;
filesystems that reject ownership changes need a pre-provisioned directory.
Compose and the Unraid template grant only the five capabilities needed for this
initialization, with read-only rootfs and no-new-privileges retained. Do not set
`--user=10002:10002` for automatic initialization. For a manually prepared state
directory, running directly as that UID/GID with all capabilities dropped remains
supported.
Settings are initialized with `force_ports: false` only for a fresh profile;
existing settings and pairing are preserved. Port environment variables only
validate expected ports; they do not reconfigure the upstream services.

In Windows PAIR, choose **Add node** and select this node (or enter its LAN IP).
Then accept the invitation inside the running container:

```bash
docker exec --user=10002:10002 nvpair python3 /app/admin.py pending
docker exec --user=10002:10002 -it nvpair python3 /app/admin.py accept
```

Enter the displayed six-digit PIN at the hidden prompt. The helper also supports
`reject`. Invitations expire; send a fresh one if necessary. Pairing state lives
under `/state/config/Nvidia Corporation/Personal AI Router`. Use fresh state for
each additional node. Never clone a running node's identity to another host.

The supervisor closes broker stdin on SIGTERM so workers drain. Three consecutive
health failures after a startup grace period make the supervisor exit; Docker's
`unless-stopped` policy restarts it. `docker compose down` intentionally stops
the service without deleting state. Back up state privately; it contains keys.

## Optional NVIDIA telemetry

PAIR's Linux collector uses `nvidia-smi` for NVIDIA GPU name, utilization, and
VRAM statistics. Install a host driver compatible with your GPU and the NVIDIA
Container Toolkit/runtime. On Unraid, see the
[Nvidia-Driver plugin](https://ca.unraid.net/apps/nvidia-driver-1aax6kn0zkg6t7).
Record the GPU UUID from `nvidia-smi --query-gpu=uuid --format=csv,noheader` in
`.env` as `NVIDIA_VISIBLE_DEVICES=GPU-...`, then run:

```bash
docker compose -f compose.yml -f examples/nvidia.yml up -d
docker exec nvpair nvidia-smi \
  --query-gpu=name,utilization.gpu,memory.used,memory.total --format=csv
```

Use the same Compose files for subsequent down/up operations. NVIDIA's `utility`
capability supplies `nvidia-smi` and NVML; a CUDA base image is unnecessary for
telemetry. See [NVIDIA's runtime documentation](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/docker-specialized.html).
Ollama separately needs compute access. Both containers can observe/use the same
GPU; PAIR reports device-wide activity. This does not establish GPU-aware routing.
GTX 1080 telemetry requires a compatible host driver; CUDA compatibility for
Ollama is a separate check. Linux AMD utilization remains unsupported upstream.

Restart PAIR after fixing NVIDIA runtime visibility: upstream can latch a failed
`nvidia-smi` probe until restart. Container CPU/RAM figures may reflect container
limits and are not guaranteed to describe the entire host.

## Unraid

See [the Unraid guide](unraid/README.md) and [local template](unraid/nvpair.xml).
This is a custom image, not a Community Applications listing or NVIDIA release.

## Optional PAIR-managed llama.cpp

Set `PAIR_ENABLE_LLAMACPP=true` in `.env` or set **Enable managed llama.cpp**
to `true` in Unraid. To run without a local Ollama, also set
`PAIR_REQUIRE_OLLAMA=false` and `PAIR_EXPECT_PROXY_PORT=0`. The Ollama facade
stays available for routing to peers.

PAIR uses TCP `8080` for the OpenAI-compatible facade and starts `llama-server`
in router mode on `127.0.0.1:8081` by default. Check both ports for conflicts
and restrict `8080` to loopback and the trusted LAN for IPv4 and IPv6, alongside
the other PAIR listeners. If you change the facade port in PAIR, update
`PAIR_EXPECT_LLAMACPP_PROXY_PORT` and the host firewall accordingly.

For CUDA inference, select the GPU as described above and set
`NVIDIA_DRIVER_CAPABILITIES=compute,utility` in `.env` when using
`examples/nvidia.yml`, or in the Unraid **NVIDIA capabilities** field. The
managed Linux/amd64 runtime uses CUDA 12.8. The selected GPU and host driver
must support that build for GPU offload. To use CPU inference, omit the GPU
override or leave GPU selection disabled in Unraid.

Run `docker compose up -d --build` with your usual Compose overrides, then
install and start the router and pull a GGUF model. Replace `org/model:quant`
with a Hugging Face repository and quantization available for that model.

```bash
docker exec --user=10002:10002 nvpair python3 /app/admin.py llamacpp install
docker exec --user=10002:10002 nvpair python3 /app/admin.py llamacpp pull org/model:quant
docker exec --user=10002:10002 nvpair python3 /app/admin.py llamacpp models
docker exec --user=10002:10002 nvpair python3 /app/admin.py status
```

The install downloads about 730 MiB of pinned server and CUDA archives, then
extracts them into persistent engine storage. Use the model ID reported by
`models` with the OpenAI-compatible endpoint at `http://127.0.0.1:8080/v1` on the
node, or through a paired client.
The `llamacpp` command also supports `start`, `stop`, `status`, and `load MODEL`.
Stop the managed router before disabling llama.cpp in the container settings.

## Experimental PAIR-managed LM Studio

Set `PAIR_ENABLE_LMSTUDIO=true` in `.env` or set **Enable managed LM Studio**
to `true` in Unraid. On a node without local Ollama, also set
`PAIR_REQUIRE_OLLAMA=false` and `PAIR_EXPECT_PROXY_PORT=0`.

PAIR manages the headless `llmster` daemon. It downloads the vendor installer
on demand and keeps the runtime under `/state/.lmstudio`. With `/storage`
mounted, startup places model downloads in `/storage/models/lmstudio`.
Without that mount, models are stored in `/state/.lmstudio/models`. The
bootstrap uses a private temporary directory on `/state`, so the appdata mount
needs room to download and extract the installer and must allow execution. Reserve
TCP `1234` for the OpenAI-compatible proxy and loopback TCP `1235` for the
managed backend. Restrict the proxy port to loopback and your trusted LAN for
IPv4 and IPv6. If PAIR uses a different proxy port, set
`PAIR_EXPECT_LMSTUDIO_PROXY_PORT` to that port or `0` to accept any ready port.

Use these commands from the container Console. Replace `org/model` with a
Hugging Face GGUF repository and `MODEL_KEY` with the key shown by `models`.

```bash
python3 /app/admin.py lmstudio install
python3 /app/admin.py lmstudio pull org/model
python3 /app/admin.py lmstudio models
python3 /app/admin.py lmstudio load MODEL_KEY
```

Use the LM Studio endpoint shown by PAIR to send a request. Give PAIR a few
seconds to discover a newly downloaded model before sending its first request.
The command also supports `start`, `stop`, and `status`. Stop the daemon before
disabling LM Studio in the container settings. CUDA requires a compatible LM
Studio runtime, host driver, and GPU access through the NVIDIA Compose override
or Unraid template.

## Engine and model storage

The Unraid template maps `/mnt/user/nvpair` to `/storage`. Startup creates
`engines/`, `models/llamacpp/`, and, when LM Studio is enabled,
`models/lmstudio/` inside that share. Startup sets these subdirectories and
`models/` to UID/GID `10002:10002` with mode `0700`.
The share root's ownership and permissions are preserved. Existing contents are
not recursively re-owned. Use dedicated storage for one node.

Settings and pairing remain in appdata through `/state`. Startup creates these
internal symlinks so upstream can keep its expected paths:

| PAIR path in the container | Target | Unraid host location |
| --- | --- | --- |
| `/state/config/Nvidia Corporation/Personal AI Router/engine-bin` | `/storage/engines` | `/mnt/user/nvpair/engines` |
| `/state/.llamacpp` | `/storage/models/llamacpp` | `/mnt/user/nvpair/models/llamacpp` |
| `/state/.lmstudio/models` (LM Studio enabled) | `/storage/models/lmstudio` | `/mnt/user/nvpair/models/lmstudio` |

For Compose, set `PAIR_STORAGE_DIR` in `.env` to a dedicated absolute path outside
appdata, then use:

```bash
docker compose -f compose.yml -f examples/engine-storage.yml up -d --build
```

Use the same override for subsequent Compose operations. Setting up storage is
independent of enabling llama.cpp. Without `/storage`, its engine and models
are kept in the `/state` volume. Ollama uses its own model storage.

For existing installations, stop the container and back up state before changing
mappings. If upgrading from the two-mount layout, remove the old `engine-bin` and
`.llamacpp` mount entries and add `/mnt/user/nvpair:/storage`; existing external
files already in `engines/` and `models/llamacpp/` can remain there. Startup
replaces empty directories at the old container paths with symlinks. If those
paths contain data in appdata or point elsewhere, startup refuses to continue:
copy the contents to the appropriate external subdirectories preserving ownership,
then move the old directories out of the way. Keep backups until verified. No
automatic data migration is performed. Restore the `/storage` mapping if startup
reports that a link requires it. Legacy nested mounts remain supported when
`/storage` is absent, but must not be combined with the new layout.

If you added a separate mount at `/state/.lmstudio/models` during alpha3
testing, remove that mapping when using `/storage`. Models already in
`/mnt/user/nvpair/models/lmstudio` stay in place. If models were downloaded to
appdata, follow the migration steps above for `.lmstudio/models` only.

Importing a template does not update an existing container's settings.
See [validation results](VALIDATION.md) for the Docker and Unraid checks.

## Experimental routing-only mode

Without local Ollama, the original wrapper would restart repeatedly. This
override removes that backend health requirement while retaining broker/proxy
checks and permits whichever proxy port upstream selects:

```bash
docker compose -f compose.yml -f examples/router-only.yml up -d
docker exec --user=10002:10002 nvpair python3 /app/admin.py status
```

Inspect the actual proxy port, adjust LAN restrictions accordingly, pair, and
test a model hosted on a peer. This mode has unit coverage but has **not** had
an end-to-end container test. It does not solve upstream WSL/NAT discovery gaps.

## Optional read-only dashboard

Set `PAIR_ENABLE_DASHBOARD=true` in `.env` or turn on **Enable read-only
dashboard** in Unraid. Open `http://HOST:8765/` using the container host's LAN
address. If the port is already in use, set `PAIR_DASHBOARD_PORT` to a free
TCP port and use that in the address.

The page shows pairing and online state, engine health, local ports, and service
alerts when PAIR reports them. Expand a node's **Hardware** row to see the
reported GPUs, VRAM, utilization, CPU, and RAM. **Model availability** groups
exact model IDs by engine and shows which nodes the local proxy can consider,
where the model is loaded or cached, and where inventory is unavailable.

**Recent jobs** shows the origin, serving node, and queue and run times when
PAIR supplies the timestamps. Search by model or node, filter by status, and
use **Older jobs** to browse the broker's retained history 20 jobs at a time.
The dashboard refreshes every few seconds. The web listener uses unauthenticated
HTTP on IPv4. Restrict its port to the trusted LAN and leave internet port
forwarding off.

## Development and verification

```bash
python3 -m unittest discover -s tests -v
docker compose config --quiet
NVIDIA_VISIBLE_DEVICES=GPU-EXAMPLE docker compose -f compose.yml -f examples/nvidia.yml config --quiet
docker compose -f compose.yml -f examples/router-only.yml config --quiet
PAIR_STORAGE_DIR=/mnt/user/nvpair docker compose -f compose.yml -f examples/engine-storage.yml config --quiet
```

`./build.sh` builds the Linux/amd64 image locally and uses [VERSION](VERSION)
for both registry tags and the OCI version label. It produces
`greggee/nvpair-container:1.2.0-alpha4` and
`ghcr.io/ggee/nvpair-container:1.2.0-alpha4`. Compose and the Unraid template
use the GHCR tag.
Builds use a digest-pinned Python base and verify the official archive SHA-256
before extraction.

To publish to GHCR, build the image, sign in to `ghcr.io` with your GitHub
username and a classic personal access token with `write:packages`, then run
`./publish.sh`. To publish the same build to Docker Hub, sign in to Docker Hub
and run `./publish.sh dockerhub`. Each command pushes the tag in `VERSION`.
Regular releases also update `:latest`. Versions with an `-alpha`, `-beta`,
or `-rc` suffix publish only their versioned tag by default. To override that
behavior, append `--latest` to update `:latest` or `--no-latest` to push
only the versioned tag.
If Docker Desktop reports that Docker is unavailable in the current WSL distro,
the script uses the Windows Docker CLI. Sign in to each registry from Windows
when using that fallback.

For a release, update `VERSION`, the Compose and Unraid image references, and
the Dockerfile's default `NVPAIR_VERSION` used by direct Docker and Compose builds.
For a wrapper-only release, change the suffix and keep `PAIR_VERSION` and
`PAIR_SHA256` together at their current values. For an upstream upgrade, update
both pins and the notices. Build and validate using isolated state.

The original adopted-Ollama wrapper was validated on an Ubuntu AMD host.
See [validation results](VALIDATION.md) for the tested Unraid deployments
and the [roadmap](ROADMAP.md) for remaining checks.

## License

The `nvpair-container` wrapper code is licensed under the
[Apache License 2.0](LICENSE). The bundled NVIDIA PAIR software and third-party
components are distributed with their respective [licenses and notices](third-party/).
