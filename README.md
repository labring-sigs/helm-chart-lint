# Helm Chart Lint

`helm-chart-lint` is a small Helm chart checker with a generic baseline and optional project rulesets. The bundled Sealos Pro ruleset adds stricter checks for the Sealos install package style, while the default mode stays suitable for ordinary Helm charts.

## Quick Start

From this directory:

```bash
python3 scripts/check-helm-charts.py check --root <repo>
```

Use the Sealos Pro ruleset only for repositories that follow the Sealos Pro install package contract:

```bash
python3 scripts/check-helm-charts.py check --root ../sealos-pro --ruleset rulesets/sealos-pro.yaml
```

Or install it in editable mode:

```bash
python3 -m pip install -e .
helm-chart-lint check --root <repo>
```

You can skip Helm execution when you only want static checks:

```bash
python3 scripts/check-helm-charts.py check --root <repo> --no-helm
```

## What The MVP Checks

- Discovers Helm charts by scanning for `Chart.yaml`.
- Runs `helm lint` and `helm template` when `helm` is available.
- Checks chart metadata basics.
- Checks chart files for required metadata and `values.yaml`.
- Checks template text for hard-coded namespaces, broad added Linux capabilities, host networking, privileged mode, host paths, scalar image values, and likely secret material.
- Treats `capabilities.drop: [ALL]` as valid hardening and only warns on `capabilities.add: [ALL]`.
- With the Sealos Pro ruleset, checks first-party charts for `_helpers.tpl`, standard helper definitions, `<chart>-values.yaml`, `values.schema.json`, Sealos `tools.sh`, `ensure_global_values_ready_for_component`, and parseable `helm_default_values` calls.

The checker intentionally reports some legacy issues as warnings so existing repositories can adopt the standard incrementally.

## Rulesets

Rulesets are simple YAML files with top-level scalar values and lists. The default ruleset enables no project-specific rules. `rulesets/sealos-pro.yaml` enables:

- `sealosPackageValues`: require and cross-check Sealos `<chart>-values.yaml` files for strict first-party charts.
- `sealosInstallScripts`: check Sealos install scripts for the shared `tools.sh` contract.
- `helmDefaultValues`: validate parsed `helm_default_values` calls.
- `strictHelpers`: require standard helper definitions for strict first-party charts.
- `valuesSchema`: warn when strict first-party charts have no `values.schema.json`.

Use `strictCharts` and `vendoredCharts` patterns to scope project-specific enforcement. Keep ordinary third-party or independent charts on the default baseline unless they intentionally follow that project's style.

## Exit Codes

- `0`: no errors
- `1`: at least one error
- `2`: invalid invocation or ruleset

Warnings do not fail the command unless `--strict-warnings` is set.
