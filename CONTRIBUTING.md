# Contributing to Okto Pulse

Thank you for contributing to the Community edition of Okto Pulse.

## Development Setup

Python 3.11 or newer and Node.js are required. Clone the Core and Community
repositories as siblings:

```bash
git clone https://github.com/OktoLabsAI/okto-pulse-core.git okto_labs_pulse_core
git clone https://github.com/OktoLabsAI/okto-pulse.git okto_labs_pulse_community
cd okto_labs_pulse_community
pip install -e ../okto_labs_pulse_core -e ".[dev]"
```

These checkout names match the committed `tool.uv.sources` paths. For uv-based
development, run `uv sync --locked --extra dev` from this directory. Docker/CI
uses the separate `okto-pulse-core` / `okto-pulse` layout and installs with pip.
When using `build.sh` with the uv checkout names above, set
`OKTO_PULSE_CORE_DIR="$(pwd)/../okto_labs_pulse_core"` to select the sibling explicitly.

The Community CI prefers an `okto-pulse-core` branch with the same name as the
Community branch and falls back to Core `main` when none exists. Create matching
branches in both repositories when a change spans the package boundary.
The fallback does not validate a coordinated Core/Community change. Record and
test the exact pair of commits; release builds check out both repositories at
the same tag.

Before behavioral tests against installed wheels, compare all Python files under
`site-packages/okto_pulse/` byte for byte with both local `src/` trees. Use fresh
disposable test processes after reinstalling. Direct source runs must include
both repositories in `PYTHONPATH` (`core/src;community/src` on Windows, using the
actual checkout paths).

## Architecture

`src/okto_pulse/community/adapters/` owns SQLAlchemy, Okto Grafx, filesystem,
scheduler, telemetry, and HTTP client mechanics. REST routers live in `api/`;
the compiled SPA lives in `frontend_dist/`. Core owns domain rules and public
Protocols. Adapters consume those ports instead of private Core modules; add a
missing port in Core instead of duplicating its rules or granting an exception.
Validate both repositories and wheels with `okto-pulse-saas-closure`; every
transitional budget must remain zero.

## Tests

Run the standard Community suite:

```bash
pytest -q -m "not e2e and not stress" tests
```

### Local CI (pre-push)

This repository's GitHub Actions CI could not run for months, so gates rotted
unnoticed. Run the CI locally before pushing:

```bash
scripts/local-ci.sh --install-hook   # one-time per clone; runs the fast gate on push
scripts/local-ci.sh                  # fast mode (~3 min), same as the hook
scripts/local-ci.sh full             # full ci.yml parity (~1-2 h)
```

Known pre-existing failures are allowlisted in
`scripts/local-ci-known-failures.txt`; everything new blocks the push. See
[docs/LOCAL_CI.md](docs/LOCAL_CI.md) for the full guide, the ci.yml parity
map, and environment gotchas (Node version, `omni_flow_portal_bar` sibling,
Python versions). Bypass a single push with `LOCAL_CI_SKIP=1 git push`.

Run a focused test while iterating:

```bash
pytest -q tests/test_specific.py::test_name
```

The `e2e` and `stress` suites are opt-in because they require disposable runtime
state and take longer. Documentation-only changes can run the focused contributor
contract plus the frontend checks that cover edited files.

## Frontend

All application UI copy must be in English, including accessible labels, help,
notifications, and backend messages displayed by the frontend. Requirement lint
language profiles describe authored content, not the application's UI language.
Keep user-authored content and immutable audit records in their original language.
When changing text stored in derived projections, invalidate the old projection
version so installed instances regenerate the displayed copy.

```bash
cd frontend
npm install
npm run lint
npm run test
npm run build
```

The build command synchronizes compiled frontend assets into the Python package;
include those generated changes when frontend behavior changes.

## Pull Requests

1. Branch from `main` and keep the change focused.
2. Add or update tests for behavior changes.
3. Run the relevant Python and frontend checks.
4. Link the issue in the pull request description.
5. Resolve all required checks and review discussions.

By submitting a contribution you agree to the [Contributor License Agreement](./CLA.md).
The CLA check is provided by the repository's external GitHub integration.

Please report security issues through the process in [SECURITY.md](./SECURITY.md),
not through a public issue.
