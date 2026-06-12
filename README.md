# Helm Chart Lint

`helm-chart-lint` is a small, project-specific Helm chart checker. The MVP targets the Sealos Pro chart style guide, but the checker is kept outside `sealos-pro` so it can review other repositories too.

## Quick Start

From this directory:

```bash
python3 scripts/check-helm-charts.py check --root ../sealos-pro --ruleset rulesets/sealos-pro.yaml
```

Or install it in editable mode:

```bash
python3 -m pip install -e .
helm-chart-lint check --root ../sealos-pro --ruleset rulesets/sealos-pro.yaml
```

You can skip Helm execution when you only want static checks:

```bash
python3 scripts/check-helm-charts.py check --root ../sealos-pro --ruleset rulesets/sealos-pro.yaml --no-helm
```

## What The MVP Checks

- Discovers Helm charts by scanning for `Chart.yaml`.
- Runs `helm lint` and `helm template` when `helm` is available.
- Checks chart metadata basics.
- Checks first-party charts for `_helpers.tpl`, standard helper definitions, `values.yaml`, `<chart>-values.yaml`, and `values.schema.json`.
- Checks install scripts for Sealos `tools.sh`, `ensure_global_values_ready_for_component`, and parseable `helm_default_values` calls.
- Checks template text for hard-coded namespaces, install-time template mutation patterns, broad capabilities, host networking, privileged mode, and likely secret material.

The checker intentionally reports some legacy issues as warnings so existing repositories can adopt the standard incrementally.

## Exit Codes

- `0`: no errors
- `1`: at least one error
- `2`: invalid invocation or ruleset

Warnings do not fail the command unless `--strict-warnings` is set.
