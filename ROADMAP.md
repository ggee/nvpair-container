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

## Engine support

Externally managed Ollama is the default and the only planned externally
managed backend. Each additional engine is opt-in, managed by PAIR, and
serves clients through its PAIR proxy.

- [x] **Add opt-in PAIR-managed llama.cpp.** Enable the facade, add headless
  engine and model commands, and provide NVIDIA compute configuration.
- [ ] **Validate llama.cpp on Unraid.** Confirm GPU offload, streamed inference
  from a paired node, and persistence under `/storage` after recreation.
- [ ] **Add PAIR-managed LM Studio after the first stable release.** Verify
  headless `llmster` installation, model loading, and inference through its proxy.
- [ ] **Add PAIR-managed vLLM after LM Studio.** Verify runtime dependencies,
  GPU access, model loading and switching, and inference through its proxy.
- [ ] **Validate PAIR-managed engine updates.** Test install, update, and
  restart for supported managed engines, including recovery after an
  interrupted update. Verify that externally managed Ollama remains under
  its operator's control.

Revisit adoption of an externally managed LM Studio instance if users request it.

## Headless operation and platforms

- [ ] **Validate router-only inference.** With no local engine running,
  confirm a container can forward a request to a paired peer and stream the
  response through its proxy.
- [ ] **Integrate the upstream terminal UI.** Connect it to the existing
  broker so operators can view status, manage pairing, and administer
  supported engines without starting another worker tree.
- [ ] **Add Linux/ARM64 images.** Pin and verify the upstream ARM64 bundle
  separately, then validate startup, pairing, and inference on ARM64 before
  publishing a multi-platform image.
