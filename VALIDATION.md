# Initial validation — 2026-11-06

Completed in WSL:

- All 11 Python tests passed, including an actual private Unix-socket RPC
  round trip, unhealthy-backend/proxy rejection, router-mode health behavior,
  preservation of existing settings, archive checksum/path validation, and XML
  template defaults.
- The cached official v1.0.0 services archive matched the pinned SHA-256 and
  extracted successfully using the project's extraction code (14 files).
- Docker Compose v2.39.4 `config --quiet` passed for the base configuration,
  NVIDIA override, and routing-only override. The temporary Compose executable
  was verified against the official release checksum.

Pending:

- Build the Docker image and validate runtime startup, health, pairing,
  shutdown/restart, and persistent identity using isolated state.
- Install the template on Unraid and validate its generated container settings.
- Confirm GTX 1080 driver/runtime visibility, non-root `nvidia-smi`, and live
  telemetry in Windows PAIR.
- Validate routing-only inference through a paired peer and inspect its actual
  proxy port.

Docker is unavailable in the current WSL distro. The original Ubuntu deployment
is evidence for the starting wrapper, not runtime validation of this derivative.
No production services were changed and no model requests were submitted.

## Automatic state initialization — 2026-11-06

- All 14 Python tests passed, including private-directory creation, existing
  identity preservation, and rejection of symlink/file state paths.
- Base, NVIDIA, and routing-only Compose configurations validated; Unraid XML
  parsed successfully.
- Built the updated Linux/amd64 image using Docker Desktop from WSL. Upstream
  PAIR remains at the same pinned version and SHA-256; the image tag stays `1.0.0`.
- Actual network-isolated Docker containers with disposable volume state verified
  initialization of a root-owned directory, repeated startup with existing private
  state, writable PAIR profile initialization, and direct non-root startup with
  pre-provisioned state. The process ran as UID/GID 10002, with no unrelated groups,
  zero effective/permitted capabilities, and no ability to regain UID 0. Directory
  mode was 0700 and a new private test identity was 0600 and survived restart.
- Missing initialization capabilities caused startup to fail before executing
  the application command. All disposable test volumes were removed.

These entrypoint checks executed Python probes, not PAIR workers. Full PAIR
startup, pairing, inference, GPU telemetry, and Unraid host validation remain
pending. No image was pushed and no host deployment was performed.

## Separate engine and model storage — 2026-11-14

- Built `nvpair-storage-test:local` with Docker Desktop 4.79.0 / Engine 29.5.3
  through the Windows CLI. The build downloaded and checksum-verified the pinned
  upstream v1.0.0 archive.
- Ran two network-isolated disposable containers with the read-only rootfs,
  startup capabilities, and no-new-privileges configuration used by the template.
  Separate disposable volumes were mounted at `/state`, the profile's
  `engine-bin` directory, and `/state/.llamacpp`.
- The real entrypoint initialized Docker-created parent directories and the
  storage mounts. Probes confirmed UID/GID 10002, no supplementary groups, zero
  effective capabilities, mode 0700 directories, and writable settings, engine,
  and model locations. Marker contents survived container recreation.
- Inspected each volume independently to verify engine/model markers were in
  their dedicated volumes and absent from the underlying state volume. All
  disposable volumes were removed after testing.

These checks used Python probes and marker files, not installed inference engines
or downloaded models. They establish Docker storage separation and persistence
with nested volumes; Unraid host bind mounts, llama.cpp installation/inference,
GPU access, and full PAIR startup/pairing remain unvalidated. The test image is
local only; no image was published and no host service was deployed.

## Wrapper revision tag — 2026-11-14

- Built the local image `greggee/nvpair-container:1.0.0-2`, with matching OCI
  image-version label. PAIR version 1.0.0 and its archive SHA-256 are unchanged.
- Compose and the Unraid template now reference this revision. Future
  container releases increment the suffix independently of the PAIR version;
  development changes and test rebuilds retain the current tag.
- No image was pushed to a registry.

## Single external share — 2026-11-14

- Initially tested this layout under a temporary `1.0.0-3` tag, then rebuilt it
  as `greggee/nvpair-container:1.0.0-2` to retain the current release revision.
  PAIR version and checksum remain unchanged. Development rebuilds keep the
  current tag until a new container version is released.
- All 21 Python tests passed. Base, NVIDIA, routing-only, external-storage,
  and combined NVIDIA/external-storage Compose configurations validated, along
  with the Unraid XML. The template now contains only `/state` and `/storage`
  path mappings.
- Real network-isolated Docker containers used disposable state and storage
  volumes. Startup created private `engines`, `models`, and `models/llamacpp`
  subdirectories and replaced empty legacy directories with the expected
  symlinks. The storage volume root's original ownership and mode were preserved.
- Verified writable linked paths as UID/GID 10002 with no unrelated groups and
  zero effective capabilities, persistence across container recreation, and
  direct non-root startup on initialized storage. Independent volume inspection
  confirmed settings/links in state and engine/model marker files in storage.
- Confirmed startup refuses a nonempty existing model directory and leaves its
  file contents intact. Unit coverage also checks conflicting mounts, unexpected
  symlinks, symlinked storage directories, and a missing storage mount.
- All disposable test volumes were removed. The image was not published and no
  host services were deployed. Tests used Python probes and marker files;
  Unraid bind mounts, llama.cpp installation/inference, GPU access, and full PAIR
  startup/pairing remain unvalidated.

## Opt-in PAIR-managed llama.cpp — 2026-12-30

- All 24 Python tests passed. Validated the base and all three Compose
  overrides, the combined llama.cpp CUDA and external-storage configuration,
  and the Unraid XML.
- Built the Linux/amd64 image locally with Docker Desktop. On a disposable
  network with no published ports, PAIR installed its pinned b11146 server and
  CUDA 12.8 archives into `/storage` and started a healthy router on loopback
  port 8081 behind the facade on port 8080. The CPU backend loaded with
  `libgomp1` on the slim base.
- With the same verified server binary and fresh disposable volumes, the
  final wrapper rejected an unavailable model and downloaded and listed
  SmolLM2-135M-Instruct Q4_K_M. The OpenAI-compatible facade streamed real CPU
  inference before and after container recreation. The engine and model files
  persisted under `/storage`, and explicit stop and start worked through the
  existing broker. The health check accepted an intentional stop.
- This local test machine had no NVIDIA GPU. The disposable containers,
  volumes, and networks were removed.

## Managed llama.cpp on Unraid 7.4.1

- Upgraded an existing paired container to `1.2.0-alpha2` and enabled managed
  llama.cpp. With TCP 8080 occupied, PAIR selected TCP 8086 for its proxy and
  kept the engine on loopback TCP 8081. Ollama stayed healthy.
- A paired Windows desktop client remotely installed llama.cpp b11146 and
  downloaded `bartowski/Qwen2.5-1.5B-Instruct-GGUF:Q4_K_M` on Unraid. Verified
  that the executable and GGUF file lived under `/storage`, with pairing state
  in the separate `/state` mount.
- The Windows client's local PAIR endpoint returned Qwen chat responses, and
  its Jobs view identified the Unraid node as the serving node. The GTX 1080
  utilization rose during the longer request. `nvidia-smi` attributed 4,828 MiB
  of VRAM to the managed `/storage/engines/llamacpp/llama-server` process.
- Previewed the revised template in Unraid's Add Container form. A fresh
  template installation, streamed cross-node inference, and post-recreation
  inference with the same stored model still need separate Unraid tests.

## Experimental PAIR-managed LM Studio in `1.2.0-alpha3`

- All 27 Python tests passed. Validated Compose, including the NVIDIA and
  external storage settings, and parsed the Unraid template XML.
- On Linux/amd64 under Docker Desktop, PAIR installed and started
  `llmster 0.1.6-1` with a read-only root filesystem, no published ports, and
  no GPU access. The backend reported healthy on loopback TCP 1235 and PAIR
  served its OpenAI-compatible facade on TCP 1234.
- Downloaded and loaded SmolLM2-135M-Instruct Q4_K_M through the broker and
  streamed CPU inference through PAIR before and after container recreation.
  The executable and GGUF persisted in `/state/.lmstudio`. Start and stop
  worked through the CLI, and the health check accepted an intentional stop.
  After recreation, the health check passed with both managed proxies enabled.

### Automatic LM Studio model storage

- All 29 Python tests passed, and the Compose configurations and Unraid XML
  validated. The tests cover startup creating the model directory, preserving
  existing models, and rejecting conflicting nested mounts.
- On an isolated Docker Desktop node with fresh state and storage volumes,
  startup linked `/state/.lmstudio/models` to `/storage/models/lmstudio`.
  PAIR installed `llmster` under `/state/.lmstudio` and downloaded
  SmolLM2-135M-Instruct Q4_K_M to the storage volume. Streamed CPU inference
  through PAIR passed before and after recreation with the same volumes.

### Managed LM Studio on Unraid 7.4.1

- Restarted the upgraded container on Tower with managed LM Studio enabled.
  Startup created `/mnt/user/nvpair/models/lmstudio` with mode `0700` and
  UID/GID `10002:10002`. The model path resolved to
  `/storage/models/lmstudio` inside the container. Pairing persisted, and
  Ollama and llama.cpp stayed healthy.
- Enabled managed LM Studio from the paired REDBARN desktop and downloaded
  SmolLM2-135M-Instruct Q8_0. Verified the GGUF on Tower's storage share.
  REDBARN sent a chat request through its local PAIR endpoint at
  `127.0.0.1:1234` and received a response. The Jobs view showed
  **Requested from REDBARN** and **Ran on Tower**. Tower's LM Studio proxy was
  ready on TCP 1236.
- GPU offload and inference after recreating the Unraid container with the
  downloaded model still need validation.

## Read-only dashboard in `1.2.0-alpha4`

- All 31 Python tests passed. Validated Compose configurations, Unraid XML,
  and the version references. Built both registry tags locally.
- Headless Edge rendered the dashboard from an isolated Docker Desktop
  container using the real PAIR broker. With an Ollama test fixture behind
  the real PAIR proxy, the status API reported engine health, the model, and
  a completed job with both the request origin and serving node.
- Paired two disposable PAIR containers and verified that the dashboard
  reported the second node as online and paired. The dashboard port stayed
  closed on the node where the dashboard was disabled.
- Accessed the dashboard from another machine on the Unraid LAN. Confirmed
  the live page showed node membership, current engine status, and recent
  routed jobs, with the broker snapshot updating about every five seconds.
- Browser-tested the revised Nodes panel at 390 px and 1130 px with Tower's
  status as a fixture. Confirmed model counts and loaded labels, no page
  overflow, and that open inventories and keyboard focus survive an update.
- Browser-tested Recent jobs at 320 px and 1130 px. Confirmed the request
  origin and serving node fit without horizontal scrolling, older jobs show
  the date, and a routine refresh leaves the live status region alone.
  Simulated delayed, failed, and recovered refreshes and confirmed status
  changes while the last successful snapshot remained visible.
- Browser-tested the cluster summary at 320 px and 1130 px. Tower's snapshot
  showed four nodes with three online, three remote cards, and Tower's
  identity above its local engines. Also checked the standalone empty state
  and keyboard focus when a local engine changed status.
- Verified all four Recent jobs filters at 320 px and 1130 px, including
  selecting several statuses and keeping selections across refreshes.
  The 32-test suite includes a 330-job fixture that checks the 20-job limit
  and verifies failures older than the newest 20 still appear under Failed.
- Browser-tested sticky navigation at 320 px and 1130 px. The menu remained
  visible over the jobs list, section jumps cleared the header, and the Top
  link returned to the start even when clicked again after scrolling.
- Tested the expanded dashboard with a real broker and a disposable Ollama
  fixture. Confirmed local hardware data, proxy model eligibility, measured
  queue and run times, and search over completed jobs. Browser fixtures at
  390 px and 1130 px verified hardware and GPU display, service alerts, model
  availability, job filters, and loading older pages. GPU metrics in that
  browser test were sample data.
