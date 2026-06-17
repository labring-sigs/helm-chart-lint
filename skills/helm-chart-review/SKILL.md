---
name: helm-chart-review
description: Review Helm charts with the bundled helm-chart-lint checker and optional project rulesets such as Sealos Pro. Use when Codex is asked to inspect, validate, audit, or fix Helm chart structure, Chart.yaml metadata, values files, templates, install scripts, helm_default_values integration, hard-coded namespaces, unsafe privileges, or secret handling in a repository.
---

# Helm Chart Review

## Workflow

Use this skill to combine deterministic checker output with engineering review. Run the checker first, then inspect the most important findings directly in the target repository.

1. Identify the target repository or chart directory.
2. Run the bundled checker with the generic baseline. No `--ruleset` uses `rulesets/helm-generic.yaml`:

```bash
python3 <skill-dir>/scripts/check-helm-charts.py check --root <repo>
```

3. Use `--ruleset <helm-chart-lint>/rulesets/helm-generic.yaml` when CI or review notes should pin the generic baseline explicitly.
4. Add `--ruleset <helm-chart-lint>/rulesets/sealos-pro.yaml` only when the target is Sealos Pro or intentionally follows the Sealos install package pattern.
5. If `helm` is unavailable or dependencies make rendering too noisy, rerun with `--no-helm` and clearly report that Helm rendering was skipped.
6. Read `references/sealos-pro-helm-guidelines.md` when using the Sealos Pro ruleset.
7. Inspect files behind high-signal findings before recommending fixes.
8. Report findings in this order: errors, security warnings, maintainability warnings, then suggested next checks.

## Checker Use

Prefer the bundled script over ad hoc grep. Useful command variants:

```bash
python3 <skill-dir>/scripts/check-helm-charts.py check --root <repo>
python3 <skill-dir>/scripts/check-helm-charts.py check --root <repo> --no-helm
python3 <skill-dir>/scripts/check-helm-charts.py check --root <repo> --ruleset <helm-chart-lint>/rulesets/helm-generic.yaml
python3 <skill-dir>/scripts/check-helm-charts.py check --root <repo> --ruleset <ruleset>
python3 <skill-dir>/scripts/check-helm-charts.py check --root <repo> --ruleset <ruleset> --format json
```

Use `--strict-warnings` only when the user wants CI-style enforcement. Legacy repositories may intentionally have warnings while they migrate.

## Review Guidance

- Do not treat every vendored chart warning as a required rewrite. Prefer preserving upstream and documenting local exceptions.
- Treat `rulesets/helm-generic.yaml` as the default cross-project baseline. Treat project rulesets as explicit policy decisions.
- Treat first-party chart errors as actionable unless the ruleset classification is wrong.
- Verify that every `helm_default_values` source file exists and is copied by the install package flow when reviewing Sealos-style packages.
- Prioritize hard-coded namespaces, scalar image values, committed secret material, install-time template mutation, missing helpers, and broad privileges.
- When proposing fixes, reference concrete files and keep the fix scoped to chart maintainability.
