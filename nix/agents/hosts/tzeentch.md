## Host policy: Tzeentch

This workstation runs concurrent agents and services. Check workload and
capacity before launching expensive parallel builds. Coordinate resource
use and preserve other tasks' worktrees, processes and service state.

Prefer stable per-worktree builds and compatible shared compiler caches.
A new gate name or retry alone does not require a new build directory.
Keep test homes and fixtures separate from live service state.

Use the existing cargo-maintenance and nix-maintenance schedules. Avoid
overlapping cleanup jobs. Do not reset shared statistics or stop shared
cache servers for an individual task. In handoffs, identify active
processes, resource ownership and cleanup conditions.
