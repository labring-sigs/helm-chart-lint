# Sealos Pro Helm Chart Review Reference

Use this reference when reviewing Helm charts against the Sealos Pro style guide.

## Hard Requirements For New First-Party Charts

- Include `Chart.yaml`, `values.yaml`, `<chart>-values.yaml`, `values.schema.json`, and `templates/_helpers.tpl`.
- Use `apiVersion: v2`, `type: application`, SemVer chart `version`, and quoted `appVersion`.
- Define helpers for `<chart>.name`, `<chart>.fullname`, `<chart>.chart`, `<chart>.selectorLabels`, and `<chart>.labels`.
- Use standard Kubernetes labels and keep selector labels stable and minimal.
- Do not hard-code `metadata.namespace` in ordinary namespaced resources.
- Use structured image values: `image.repository`, `image.tag`, `image.pullPolicy`, and optional `registry` or `digest`.
- Do not commit real credentials, private keys, certificates, tokens, or registry auth.
- Gate privileged mode, host networking, host paths, and broad Linux capabilities behind explicit values and document why they are needed.

## Sealos Install Package Contract

- Cluster-wide install settings live in `/root/.sealos/cloud/values/global.yaml`.
- Component chart overrides live in `/root/.sealos/cloud/values/default/<component>/<file>.yaml`.
- Component scripts should source `/root/.sealos/cloud/scripts/tools.sh`.
- Component scripts should call `ensure_global_values_ready_for_component` before reading global values.
- Component scripts should use a literal one-line call:

```bash
DEFAULT_VALUES_OPTS="$(helm_default_values <component> <file>-values.yaml charts/<chart>/<file>-values.yaml)"
```

- The `helm_default_values` target file must be a basename matching `*-values.yaml` or `*-values.yml`.
- The source file basename must also match `*-values.yaml` or `*-values.yml`.
- The source path must be relative to the component version directory.

## Review Priorities

1. Treat checker `ERROR` findings as required fixes unless the ruleset is wrong.
2. Treat checker `WARN` findings as triage items: either fix them, document an accepted exception, or relax the rule only for vendored charts.
3. Give extra scrutiny to install-time template mutation, hard-coded namespaces, scalar images, missing override values, missing helpers, and committed secret material.
4. For vendored charts, prefer preserving upstream and using override values. Do not demand a full rewrite just to match first-party style.
5. For first-party charts, enforce the style guide more strictly because these charts define the local standard.
