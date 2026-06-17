# Helm Chart Lint

[English](README.md)

`helm-chart-lint` 是一个小型 Helm chart 检查器，使用显式 ruleset。默认 ruleset 是 `rulesets/helm-generic.yaml`；内置的 Sealos Pro ruleset 会追加更严格的 Sealos 安装包风格检查。

## Quick Start

在当前目录运行：

```bash
python3 scripts/check-helm-charts.py check --root <repo>
```

这等价于：

```bash
python3 scripts/check-helm-charts.py check --root <repo> --ruleset rulesets/helm-generic.yaml
```

只有当仓库遵循 Sealos Pro 安装包契约时，才使用 Sealos Pro ruleset：

```bash
python3 scripts/check-helm-charts.py check --root ../sealos-pro --ruleset rulesets/sealos-pro.yaml
```

也可以用 editable mode 安装：

```bash
python3 -m pip install -e .
helm-chart-lint check --root <repo>
```

如果只想做静态检查，可以跳过 Helm 执行：

```bash
python3 scripts/check-helm-charts.py check --root <repo> --no-helm
```

## Codex Skill

仓库同时包含一个 Codex skill：`skills/helm-chart-review`。安装方式是把 skill 目录复制到 Codex skills 目录：

```bash
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
cp -R skills/helm-chart-review "${CODEX_HOME:-$HOME/.codex}/skills/"
```

如果当前 Codex 入口需要刷新 skill 或重启 Codex，安装后执行一次刷新或重启。之后让 Codex 使用这个 skill：

```text
$helm-chart-review Review the Helm charts in <repo>
```

这个 skill 会先运行内置检查器，默认使用 `rulesets/helm-generic.yaml`，需要时也可以指定 `rulesets/sealos-pro.yaml` 等项目 ruleset。

## What The MVP Checks

- 通过扫描 `Chart.yaml` 发现 Helm charts。
- 默认使用 `rulesets/helm-generic.yaml`。
- 当启用 `helmRender` 且本机存在 `helm` 时，运行 `helm lint` 和 `helm template`。
- 启用 `chartMetadata` 时，检查 chart metadata 基础字段。
- 启用 `chartFiles` 时，检查 chart 文件是否包含必需 metadata 和 `values.yaml`。
- 启用相关规则时，检查模板文本中的硬编码 namespace、过宽 Linux capabilities、host networking、privileged mode、host paths、scalar image values 和疑似 secret 内容。
- 将 `capabilities.drop: [ALL]` 视为有效加固，只对 `capabilities.add: [ALL]` 给出 warning。
- 使用 Sealos Pro ruleset 时，会检查 first-party charts 的 `_helpers.tpl`、标准 helper definitions、`<chart>-values.yaml`、`values.schema.json`、Sealos `tools.sh`、`ensure_global_values_ready_for_component` 和可解析的 `helm_default_values` 调用。

检查器会刻意把部分历史问题报告为 warning，这样已有仓库可以渐进式接入规范。

## Rulesets

Ruleset 是只包含顶层 scalar values 和 lists 的简单 YAML 文件。默认 ruleset 是 `rulesets/helm-generic.yaml`；简短基线说明见 `docs/helm-generic-baseline.md` 或 `docs/helm-generic-baseline.zh-CN.md`。它启用：

- `chartMetadata`：要求 `Chart.yaml` 包含基础 metadata，例如 `apiVersion: v2` 和 SemVer chart version。
- `chartFiles`：要求存在 `values.yaml`。
- `standardLabels`：当 helpers 未定义标准 `app.kubernetes.io` labels 时给出 warning。
- `hardcodedNamespaces`：对硬编码 namespace 给出 warning，但允许 allowlist 中的 namespace。
- `templateSafety`：对过宽 capabilities、privileged mode、host networking 和 host paths 给出 warning。
- `imageValues`：对 scalar `.Values.image` template usage 给出 warning。
- `secretScan`：对 chart 文件中疑似 secret 内容给出 warning。
- `installTemplateMutation`：当安装脚本复制文件到 chart templates 时给出 warning。
- `helmRender`：本机存在 `helm` 时运行 `helm lint` 和 `helm template`。

`rulesets/sealos-pro.yaml` 包含通用规则，并追加：

- `sealosPackageValues`：要求并交叉检查严格 first-party charts 的 Sealos `<chart>-values.yaml` 文件。
- `sealosInstallScripts`：检查 Sealos 安装脚本是否满足共享 `tools.sh` 契约。
- `helmDefaultValues`：校验解析出的 `helm_default_values` 调用。
- `strictHelpers`：要求严格 first-party charts 提供标准 helper definitions。
- `valuesSchema`：当严格 first-party charts 没有 `values.schema.json` 时给出 warning。

使用 `strictCharts` 和 `vendoredCharts` patterns 来限定项目专属检查范围。普通第三方或独立 charts 默认保持在通用基线上，除非它们明确遵循某个项目的风格。

## Exit Codes

- `0`：没有 error
- `1`：至少一个 error
- `2`：调用方式或 ruleset 非法

除非设置 `--strict-warnings`，否则 warnings 不会导致命令失败。
