# Roadmap

This roadmap tracks work for the headless NVIDIA Personal AI Router container.
The current release uses an externally managed Ollama backend on Linux/amd64.

## Before a stable release

- [ ] **Validate Unraid inference and NVIDIA telemetry.** Send a streamed
  Ollama request from a paired client, confirm which node served it, and check
  GPU utilization during the request.
- [ ] **Document cluster upgrades and recovery.** Explain mixed-version peer
  discovery limitations, how to preserve the `/state` mount, and how to restore
  a container from a saved Unraid template after an image pull fails. Record
  verified upgrade outcomes in `VALIDATION.md`.
- [ ] **Automate release builds.** Run unit tests and validate Compose, Unraid
  XML, and version references in GitHub Actions. Build each release image once
  and publish the versioned tag to GHCR. Support Docker Hub as an optional
  mirror.

## Unraid distribution

- [ ] **Publish the template to Unraid Community Apps.** Prepare the public
  template repository with `ca_profile.xml` and support information. Test a
  fresh Unraid install against the published image, run Validate and Scan,
  then submit for review and confirm the catalog listing. [Submission guide](https://ca.unraid.net/submit/help)

## Engine support

Externally managed Ollama is the default and the only planned externally
managed backend. Each additional engine is opt-in, managed by PAIR, and
serves clients through its PAIR proxy.

- [x] **Add opt-in PAIR-managed llama.cpp.** Enable the facade, add headless
  engine and model commands, and provide NVIDIA compute configuration.
- [x] **Validate llama.cpp remote install and CUDA inference on Unraid.** A
  paired Windows client installed the engine and completed Qwen requests on
  the Unraid host. Verified `/storage` placement and GPU usage on a GTX 1080.
- [ ] **Complete Unraid streaming and recreation checks.** Verify streamed
  inference from a paired client and confirm the installed engine and model
  remain usable after recreating the Unraid container.
- [x] **Add experimental PAIR-managed LM Studio in `1.2.0-alpha3`.** Add the
  headless `llmster` lifecycle, model commands, and its PAIR proxy.
- [x] **Validate managed LM Studio storage and routing on Unraid.** Verified
  model placement on Tower's storage share and a chat response routed from
  REDBARN to Tower.
- [ ] **Validate LM Studio GPU offload and recreation on Unraid.** Confirm GPU
  use during inference and rerun inference after recreating the container.
- [ ] **Add PAIR-managed vLLM after LM Studio.** Verify runtime dependencies,
  GPU access, model loading and switching, and inference through its proxy.
- [ ] **Validate PAIR-managed engine updates.** Test install, update, and
  restart for supported managed engines, including recovery after an
  interrupted update. Verify that externally managed Ollama remains under
  its operator's control.

Revisit adoption of an externally managed LM Studio instance if users request it.

## Headless operation and platforms

- [x] **Add a read-only web dashboard.** Show node hardware, engine and model
  availability, service alerts, and searchable job history from the existing
  broker over the trusted LAN.
- [ ] **Validate router-only inference.** With no local engine running,
  confirm a container can forward a request to a paired peer and stream the
  response through its proxy.
- [ ] **Integrate the upstream terminal UI.** Connect it to the existing
  broker so operators can view status, manage pairing, and administer
  supported engines without starting another worker tree.
- [ ] **Add Linux/ARM64 images.** Pin and verify the upstream ARM64 bundle
  separately, then validate startup, pairing, and inference on ARM64 before
  publishing a multi-platform image.
