## Development environment

Inspect the actual tools and project workflow before changing them.
Prefer managed toolchains and compatible shared infrastructure. Keep
persistent machine settings in dotfiles where applicable.

Distinguish runtime, build, dependency and compiler-cache isolation.
Protect credentials, personal state and production services. Consider
what build scripts and procedural macros can access. Never weaken
required isolation for performance.

For Rust, prefer the configured Cargo and sccache defaults. Use stable
paths per worktree. Keep distinct Git worktrees in separate build
directories, even for sequential builds. Isolate concurrent outputs
when needed and reuse compatible artifacts across repeated runs.

Avoid unnecessary overrides of CARGO_HOME, CARGO_TARGET_DIR,
CARGO_BUILD_BUILD_DIR and RUSTC_WRAPPER. When independent outputs are
needed and semantics match, prefer --target-dir over a changing
CARGO_TARGET_DIR. Verify helper scripts and cache endpoints before
assuming the cache is shared or unavailable.

Protect concurrent work. Clean up your own disposable artifacts when
safe. Preserve user data, evidence, handoff materials and other tasks'
resources. Get explicit authorization before clearing shared caches
or stopping unrelated processes.
