# Generic Helm Baseline

`rulesets/helm-generic.yaml` is the default cross-project Helm chart baseline. It is intentionally conservative: it catches chart correctness and common safety risks without enforcing one project's layout or release process.

## Scope

Use this baseline for ordinary first-party or independent Helm charts. It is also a good CI default when a project has not defined a stricter local ruleset.

Do not use it as a complete style guide for a project with a stronger contract. For example, Sealos Pro charts should use `rulesets/sealos-pro.yaml` because they have install-package requirements that generic Helm charts do not share.

## Enabled Checks

- `chartMetadata`: require basic `Chart.yaml` metadata, including `apiVersion: v2` and a SemVer chart `version`.
- `chartFiles`: require `values.yaml`.
- `standardLabels`: warn when helpers do not expose standard `app.kubernetes.io` labels.
- `hardcodedNamespaces`: warn on hard-coded namespaces except allowlisted namespaces such as `kube-system`.
- `templateSafety`: warn on broad added Linux capabilities, `privileged: true`, `hostNetwork: true`, and `hostPath`.
- `imageValues`: warn on scalar `.Values.image` usage and prefer structured image values.
- `secretScan`: warn on likely committed secret material.
- `installTemplateMutation`: warn when install scripts copy files into chart templates.
- `helmRender`: run `helm lint` and `helm template` when `helm` is available.

## Severity Policy

Generic rules fail only on issues that usually mean the chart is malformed or cannot be trusted as a chart:

- invalid `Chart.yaml` basics for non-vendored charts
- missing `values.yaml` for non-vendored charts
- `helm lint` or `helm template` failures when Helm rendering is enabled

The baseline reports portability, style, and security-hardening concerns as warnings by default. Examples include hard-coded namespaces, scalar image values, host paths, host networking, privileged containers, possible secrets, and standard-label gaps.

## Explicit Non-Goals

The generic baseline does not require:

- a `<chart>-values.yaml` override file
- Sealos `helm_default_values` integration
- Sealos `/root/.sealos/cloud/scripts/tools.sh`
- a specific install script layout
- a mandatory `values.schema.json`
- a fixed helper naming scheme beyond warning on missing standard labels

Project-specific rulesets should add these requirements when they are part of that project's release contract.
