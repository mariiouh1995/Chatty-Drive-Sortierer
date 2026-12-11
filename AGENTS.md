# Engineering instructions for Ablage

Scope: the entire repository. Applies to Codex, other coding agents and human contributors. Runtime rules remain in the application policy and local configuration; this document is not a runtime configuration.

## Architecture and ownership

- Preserve the existing macOS app and local HTTP backend; prefer small changes to rewrites.
- `policy.py`: versioned shared policy and read-only download preparation.
- `analysis.py` / `analyze_content.py`: deterministic document recognition, names, evidence and duplicate analysis.
- `folder_index.py` / `checks.py` / `storage.py`: bounded, read-only discovery and isolated slow operations.
- `server.py`: validated API, approval, copy integrity and event history.
- `web/`: review UX and upload queue; `macos/`: native bridge and transport.
- Keep a new integration or plugin behind a small documented interface. Do not fork the policy or bypass the approval path.

## Non-negotiable data invariants

1. Preserve original source files. Never delete or move originals, overwrite unrelated files, create Drive folders or change sharing permissions.
2. Preparation is read-only with respect to source and destination files. It may write private review metadata locally; it may not upload.
3. Ambiguous classification, conflicting rules or uncertain document grouping require review, not a guessed destination. Use the existing configured fallback only if it exists. Never invent folder paths.
4. Approval is specific to the source version, proposed name, destination and current policy. Stale preparation must be rejected; changes require a fresh review and approval. A filename or metadata fingerprint is not a cryptographic proof of unchanged content.
5. Exact duplicate means identical bytes (SHA-256); similar names, OCR text or dates only identify possible duplicates. Incomplete searches must never be shown as proof of absence. Do not overwrite or silently discard data.
6. Distinguish local copy verified by checksum, synchronization pending/unknown and independently verified remote presence. Never report cloud success from local file existence.
7. Keep OCR, PDF grouping and new classifiers conservative: preserve inputs; record evidence; do not merge unrelated adjacent documents; route uncertain results to review. Do not represent heuristics as semantic AI.
8. Keep local-only defaults, loopback authentication, path validation, symlink protections and bounded resource use intact. Do not add credentials, real documents, personal folder structures, private logs, or user-specific routing rules to this public repository.

## Rules and compatibility

- Use the existing policy as the single source of truth. Separate immutable safety constraints from user-configurable routing and naming.
- Document precedence, conflict handling and fallback behavior. A rule change needs synthetic positive, negative, ambiguous and stale-approval test cases.
- If the persisted policy format changes, increment its schema version, validate input, migrate safely and retain compatibility or provide a documented rollback. Never silently reset a user's rules.
- Keep runtime state outside the repository. Tests use temporary directories and fictitious data, never real Drive or iCloud folders.

## UX and reliability

- KISS: one clear primary action, progressive disclosure for advanced options, plain-language statuses, actionable recovery instructions.
- Preserve existing capabilities and accessible controls. Make per-file errors, uncertainty and approval requirements visible; a batch must not hide individual failures.
- Use bounded timeouts and concurrency, explicit error handling, idempotent retries where possible, and regression tests for failure paths.
- Do not use a destructive or real-cloud integration test without explicit authorization and an isolated test destination.

## Development and release workflow

- Inspect the existing implementation, open issues and pull requests before changing anything.
- Use a focused branch, small reviewable commits and a pull request. Never force-push or merge unverified changes into main.
- Reproduce bugs in a regression test; update documentation when behavior changes.
- Run `python3 -m unittest discover -s . -p 'test_*.py'` and, for UI changes, `node scripts/test-upload-queue.cjs` and `node scripts/test-review.cjs`.
- The macOS build in `scripts/build-mac.sh` includes native upload, Python, packaging and smoke tests. Check GitHub Actions on the actual PR head; do not substitute a previous green build for current evidence.
- A release must have a clear scope, verification results and rollback path. Document checks that were not run (especially physical Mac, real cloud synchronization and OCR).
- Prefer a weekly review of open bugs, dependencies, regressions and rule gaps; only propose patches with tests and avoid speculative features. No automatic production deployment or policy expansion.
