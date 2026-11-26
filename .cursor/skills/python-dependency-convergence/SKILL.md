---
name: python-dependency-convergence
description: Resolves Python package version conflicts, updates lockfiles, and verifies environment compatibility.
---

# Python Dependency Convergence

## Goal
Ensure all Python dependencies across the workspace resolve to a single, compatible set of versions with zero conflicts and a passing test suite.

## Tooling & Constraints
* **Primary Tool:** Use `uv` as the Python package and project manager.
* **Python Version:** Target Python 3.12.
* **Pinning Policy:** Pin exact versions in lockfiles (`uv.lock`), but use loose lower-bound constraints (`>=`) in `pyproject.toml` unless a specific upper bound is required to avoid a known breaking change or security vulnerability.
* **Prohibited Actions:** Do not manually edit lockfiles. Do not force-install packages (`--no-deps`) to bypass errors. Do not install packages that is not maintained. Do not include requirements.txt or perform pip installation of packages with `pip` command

## Step-by-Step Workflow

1. **Audit Current State**
   * Inspect `pyproject.toml` and existing lockfiles.
   * Run `uv pip check` to identify broken or incompatible packages currently installed.

2. **Identify Conflict Roots**
   * Run a dry-run resolution (e.g., `uv lock --upgrade` or `uv pip compile pyproject.toml --dry-run`) to surface backtracking errors.
   * Trace conflicting transitive dependencies using `uv pip tree` or `pipdeptree`.

3. **Resolve Conflicts**
   * **Align shared constraints:** If two direct dependencies require incompatible versions of a sub-dependency, upgrade or downgrade the older direct dependency first.
   * **Isolate dev/optional dependencies:** Move heavy or restrictive tools (linters, notebooks) to optional dependency groups (`[project.optional-dependencies]`) so they do not block core production resolution.
   * **Apply targeted overrides:** Only as a last resort, use tool-specific overrides (e.g., `[tool.uv] override-dependencies`) and document the reason in a comment above the rule.

4. **Verify & Finalize**
   * Regenerate the lockfile (`uv lock`) and sync the virtual environment (`uv sync`).
   * Run `uv pip check` to confirm zero broken requirements.
   * Execute the test suite (`pytest`) to ensure version bumps did not introduce runtime regressions.