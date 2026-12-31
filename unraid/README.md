# Unraid deployment

The test template uses `ghcr.io/ggee/nvpair-container:1.2.0-alpha4`. Use the
[template XML from this checkout](nvpair.xml) so its image tag and settings
match this release. For a new installation, start with a fresh node identity
and a unique hostname such as `PAIR-UNRAID`.

The template uses NVIDIA's official 256 x 256 PAIR application icon from the
pinned `v1.2.0` release. This remains an unofficial container wrapper. The original
generated [alternative icon](../assets/nvpair-icon.png) and its
[generation prompt](../assets/nvpair-icon-prompt.txt) are preserved. To use the
alternative, set **Icon URL** in Advanced View to:

```text
https://raw.githubusercontent.com/ggee/nvpair-container/main/assets/nvpair-icon.png
```

The name shown in PAIR comes from the container hostname. In **Advanced View**,
change only `--hostname=PAIR-UNRAID` in **Extra Parameters**, for example to
`--hostname=Tower-AI`, and click **Apply** to recreate the container. Use a unique
hostname with letters, numbers, and hyphens. Unraid's container **Name** field is
separate and does not change the PAIR display name. Keep the same state mapping;
renaming does not require deleting state or creating a new pairing identity.

1. For the default Ollama setup, install Ollama separately and bind its API to
   host loopback `127.0.0.1:11434`. Configure its NVIDIA compute access separately
   if needed. For a llama.cpp-only setup, set **Require local Ollama** to `false`
   and **PAIR proxy port** to `0` before applying the template. Use the same
   values for an LM Studio node without local Ollama.
2. Copy `unraid/nvpair.xml` to the server as a local user template. From the
   checkout, run the following with `UNRAID_HOST` replaced by your server name
   or address. Then open **Docker → Add Container** and select the `nvpair`
   user template.

   ```bash
   scp unraid/nvpair.xml root@UNRAID_HOST:/boot/config/plugins/dockerMan/templates-user/my-nvpair-1.2.0-alpha4.xml
   ```
3. Select your appdata location, default `/mnt/user/appdata/nvpair`. Docker creates
   a missing directory. Startup automatically assigns the directory to
   `10002:10002` with mode `0700` before starting PAIR as that user. No manual
   `mkdir`, `chown`, or `chmod` is needed on a local filesystem supporting these
   operations. Existing identity files are preserved; ownership is not changed
   recursively. Never use a shared appdata directory or another node's state.
   Create a dedicated `nvpair` share and map **Engine and model storage**
   from `/mnt/user/nvpair` to `/storage`. Startup creates `engines/` and
   `models/llamacpp/`, and `models/lmstudio/` when LM Studio is enabled. It
   sets their ownership and permissions and links the PAIR paths to them.
   The share root's permissions are preserved. The default
   backend is Ollama. If upgrading
   from the two-mount layout, remove the old engine/model mappings. See
   [storage and migration](../README.md#engine-and-model-storage) for existing
   files; nonempty directories in appdata require manual migration.
4. For an existing installation, open its **Edit** page and set **Repository**
   to `ghcr.io/ggee/nvpair-container:1.2.0-alpha4`. Keep its `/state` and
   `/storage` mappings so pairing and models persist. If the existing
   **Extra Parameters** still include `--user=10002:10002`, remove that flag
   and add the five initialization capabilities from the XML. Preserve the
   hostname, required security flags, and GPU arguments. For llama.cpp, add
   variable `PAIR_ENABLE_LLAMACPP` set to `true` if the existing form lacks
   **Enable managed llama.cpp**. Click **Apply** on the existing container.
   Copying the XML creates a template for new installs. Existing containers
   use their saved settings.
5. Verify host port availability and enforce the trusted-LAN IPv4/IPv6 boundary
   described in the main README before starting. The Ubuntu systemd/firewall
   units are not part of this image. Enable Unraid autostart after validation.
6. For NVIDIA telemetry, install the Nvidia-Driver plugin with a driver compatible
   with your GPU. In Advanced View, append `--gpus=all` to **Extra Parameters**,
   set **NVIDIA GPU selection** (`NVIDIA_VISIBLE_DEVICES`) to `all`, and leave
   **NVIDIA capabilities** (`NVIDIA_DRIVER_CAPABILITIES`) as `utility`. To select
   one GPU instead, use `--runtime=nvidia` with its `GPU-...` UUID, obtained using
   `nvidia-smi --query-gpu=name,uuid --format=csv,noheader`. Preserve the existing
   extra flags. Leave selection at `void` to disable GPU exposure. Apply recreates
   the container so PAIR can detect the GPU at startup. Configure Ollama's compute
   access separately; AMD GPU utilization telemetry is not supported here.
7. Start the container and check its health. Send an invitation from your PAIR
   desktop client. In Unraid's **Docker** tab, click the running **nvpair**
   container's icon and select **Console**. Inside that Console, run:

   ```bash
   python3 /app/admin.py accept
   ```

   Enter the PIN displayed by the inviting PAIR client. To check status in the
   same Console, run:

   ```bash
   python3 /app/admin.py status
   ```

   The Console opens as root for administration; the running PAIR services use
   UID/GID `10002:10002`. These helpers communicate with the existing service.
   Verify a streamed inference request originating from another node.

For optional PAIR-managed llama.cpp, set **Enable managed llama.cpp** to `true`.
If this node has no local Ollama, set **Require local Ollama** to `false` and
**PAIR proxy port** to `0`. For CUDA inference with the selected GPU, change
**NVIDIA capabilities** to `compute,utility`. Apply, then install the router and
pull a model from the container Console using the
[managed llama.cpp commands](../README.md#optional-pair-managed-llamacpp).
Allow proxy TCP `8080` only on loopback and the trusted LAN. The managed router
uses loopback TCP `8081` by default.

For experimental managed LM Studio, set **Enable managed LM Studio** to
`true` or add `PAIR_ENABLE_LMSTUDIO=true` to an existing container. Allow
proxy TCP `1234` on loopback and the trusted LAN, and leave TCP `1235` free
for the loopback backend. If PAIR selects a different proxy port, restrict
that port and set **LM Studio proxy port** to the selected port or `0`.
The runtime stays in appdata under
`/state/.lmstudio`. Startup creates `/mnt/user/nvpair/models/lmstudio` for
downloads using the existing **Engine and model storage** mapping. If you
previously added a separate LM Studio model mount or downloaded models to
appdata, see [storage and migration](../README.md#engine-and-model-storage).
Follow the
[managed LM Studio commands](../README.md#experimental-pair-managed-lm-studio)
to install `llmster` and test inference.

To open the read-only dashboard, set **Enable read-only dashboard** to `true`.
For an existing container, add `PAIR_ENABLE_DASHBOARD=true` as a Variable.
In **Advanced View**, set **WebUI** to `http://[IP]:8765/` if the field is blank.
Apply the changes, then click the container icon and select **WebUI**.
If TCP 8765 is already in use, set **Dashboard port** (`PAIR_DASHBOARD_PORT`)
to a free port and use the same number in **WebUI**. Unraid substitutes the
host IP in the link. Allow access to the selected port from the trusted LAN only.

For telemetry, run this in the container Console, then inspect the node in
Windows PAIR during a short Ollama generation:

```bash
nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total --format=csv
```

Keep read-only rootfs, non-root PAIR workers, the template capabilities and
no-new-privileges unless a specific, diagnosed host compatibility issue requires
a change.

[Unraid container settings reference](https://docs.unraid.net/go/docker-management/).
See [Unraid validation results](../VALIDATION.md#managed-llamacpp-on-unraid-741)
for the existing-container upgrade, remote inference, and CUDA checks.
