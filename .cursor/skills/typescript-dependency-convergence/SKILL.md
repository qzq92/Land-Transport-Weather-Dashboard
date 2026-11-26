---
name: typescript-dependency-convergence
description: Align, deduplicate, and converge TypeScript and @types/* dependency versions across a pnpm workspace using catalogs, overrides, and deduplication.
---

# TypeScript Dependency Convergence (pnpm)

## Objective
Converge all workspace packages onto a single version of `typescript` and consistent `@types/*` versions to eliminate duplicate-type errors (`TS2345`/`TS2322`), peer-dependency splits, and redundant `node_modules` entries.

## Workflow

### 1. Audit Workspace Drift
Inspect current version mismatches and duplicate resolutions across `pnpm-lock.yaml`:
- Check `typescript` versions: `pnpm why typescript`
- List top-level dependencies across packages: `pnpm list -r --depth=0`
- Audit `@types/*` packages (especially `@types/node`, `@types/react`, `@types/react-dom`) for multiple installed versions.

### 2. Centralize Versions in `pnpm-workspace.yaml`
Define single-source-of-truth versions using pnpm catalogs rather than repeating version strings across packages:

```yaml
packages:
  - 'apps/*'
  - 'packages/*'

catalog:
  typescript: ~5.8.0
  '@types/node': ^22.0.0
  '@types/react': ^19.0.0
  '@types/react-dom': ^19.0.0
```

- Update child `package.json` files to reference `"catalog:"` for all converged dependencies.
- Keep `typescript` at the workspace root `devDependencies` as well so root-level tooling and editors share the same binary.

### 3. Resolve Transitive Splits
If third-party packages pull in conflicting `@types/*` versions:
- Prefer `pnpm.overrides` in the root `package.json` only when major versions are compatible:
  ```json
  {
    "pnpm": {
      "overrides": {
        "@types/react": "\$@types/react"
      }
    }
  }
  ```
- Use the `$package` syntax so overrides stay synced with your root/catalog version automatically.

### 4. Deduplicate & Verify
- Prune duplicate entries from the lockfile:
  ```bash
  pnpm dedupe && pnpm install
  ```
- Confirm no drift remains:
  ```bash
  pnpm dedupe --check
  ```
- Run a full workspace type-check to verify zero compiler regressions:
  ```bash
  pnpm -r run typecheck
  ```

## Guardrails
- **Never force incompatible major versions**: If a legacy package requires an older `@types/*` major version, upgrade or isolate that consumer instead of forcing an override.
- **Pin `typescript` with tilde (`~`)**: Allow patch fixes while preventing unexpected minor-version strictness changes across the monorepo.
- **Keep `@types/*` in `devDependencies`**: Never place `@types/*` in runtime `dependencies` unless publishing a library that publicly re-exports those types.
