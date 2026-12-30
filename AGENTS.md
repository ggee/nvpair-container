# nvpair-container

This is an independent headless container wrapper for NVIDIA Personal AI Router.
Keep upstream versions and download checksums pinned together. Preserve upstream
license and third-party notices. Do not commit state, certificates, keys, or PINs.

Run `python3 -m unittest discover -s tests -v` and validate Compose and Unraid XML
after changes. Use isolated state for runtime tests. Do not start a second PAIR
worker tree on ports already used by another node. Host networking exposes
listeners: document the ports and preserve trusted-LAN restrictions.

Do not deploy to a host, publish an image/repository, or create a commit unless
the user asks. Do not claim Unraid or GPU validation based on mocked tests.

## Working rules

- Treat all existing worktree changes as user-owned unless you made them in the
  current task. Inspect `git status` before editing and do not discard changes.
- Do not place passwords, tokens, private keys, or personal identifiers in the
  repository.
- Keep externally reachable services restricted to the trusted LAN or an SSH
  tunnel. Preserve private bindings unless the user explicitly requests a
  network exposure change.
- At each completed milestone, provide the user with focused `git status`,
  `git add`, and `git commit` commands (including a suggested commit message).
  Do not create the commit unless the user asks.