# Helm Chart Lint

[中文](README.zh-CN.md)

`helm-chart-lint` is a small Helm chart checker with explicit rulesets. The default ruleset is `rulesets/helm-generic.yaml`; the bundled Sealos Pro ruleset adds stricter checks for the Sealos install package style.

## Quick Start

From this directory:

```bash
python3 scripts/check-helm-charts.py check --root <repo>
```

This is equivalent to:

```bash
python3 scripts/check-helm-charts.py check --root <repo> --ruleset rulesets/helm-generic.yaml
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

## Codex Skill

The repository also includes a Codex skill at `skills/helm-chart-review`. Install it by copying the skill directory into your Codex skills directory:

```bash
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
cp -R skills/helm-chart-review "${CODEX_HOME:-$HOME/.codex}/skills/"
```

Restart Codex or refresh skills if your Codex surface requires it. Then ask Codex to use the skill:

```text
$helm-chart-review Review the Helm charts in <repo>
```

The skill runs the bundled checker first, uses `rulesets/helm-generic.yaml` by default, and can be pointed at project rulesets such as `rulesets/sealos-pro.yaml` when needed.

## What The MVP Checks

- Discovers Helm charts by scanning for `Chart.yaml`.
- Uses `rulesets/helm-generic.yaml` by default.
- Runs `helm lint` and `helm template` when `helmRender` is enabled and `helm` is available.
- Checks chart metadata basics when `chartMetadata` is enabled.
- Checks chart files for required metadata and `values.yaml` when `chartFiles` is enabled.
- Checks template text for hard-coded namespaces, broad added Linux capabilities, host networking, privileged mode, host paths, scalar image values, and likely secret material when the related rules are enabled.
- Treats `capabilities.drop: [ALL]` as valid hardening and only warns on `capabilities.add: [ALL]`.
- With the Sealos Pro ruleset, checks first-party charts for `_helpers.tpl`, standard helper definitions, `<chart>-values.yaml`, `values.schema.json`, Sealos `tools.sh`, `ensure_global_values_ready_for_component`, and parseable `helm_default_values` calls.

The checker intentionally reports some legacy issues as warnings so existing repositories can adopt the standard incrementally.

## Rulesets

Rulesets are simple YAML files with top-level scalar values and lists. The default ruleset is `rulesets/helm-generic.yaml`; see `docs/helm-generic-baseline.md` or `docs/helm-generic-baseline.zh-CN.md` for the short baseline guide. It enables:

- `chartMetadata`: require basic `Chart.yaml` metadata such as `apiVersion: v2` and SemVer chart versions.
- `chartFiles`: require `values.yaml`.
- `standardLabels`: warn when helpers do not define standard `app.kubernetes.io` labels.
- `hardcodedNamespaces`: warn on hard-coded namespaces except allowlisted namespaces.
- `templateSafety`: warn on broad added capabilities, privileged mode, host networking, and host paths.
- `imageValues`: warn on scalar `.Values.image` template usage.
- `secretScan`: warn on likely secret material in chart files.
- `installTemplateMutation`: warn when install scripts copy files into chart templates.
- `helmRender`: run `helm lint` and `helm template` when `helm` is available.

`rulesets/sealos-pro.yaml` includes the generic rules and adds:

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
