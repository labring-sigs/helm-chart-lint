# 通用 Helm 基线

`rulesets/helm-generic.yaml` 是默认的跨项目 Helm chart 基线。它刻意保持保守：检查 chart 正确性和常见安全风险，但不强制某个项目自己的目录布局或发布流程。

## 适用范围

普通一方项目或独立 Helm chart 默认使用这套基线。项目还没有定义更严格规则时，也可以把它作为 CI 默认检查。

如果项目本身有更强约束，不要只用这套基线。例如 Sealos Pro chart 应使用 `rulesets/sealos-pro.yaml`，因为它还有通用 Helm chart 不共享的 install package 要求。

## 启用的检查

- `chartMetadata`：检查 `Chart.yaml` 基础字段，包括 `apiVersion: v2` 和 SemVer chart `version`。
- `chartFiles`：要求存在 `values.yaml`。
- `standardLabels`：helper 中缺少标准 `app.kubernetes.io` labels 时给出 warning。
- `hardcodedNamespaces`：硬编码 namespace 默认 warning，但允许 `kube-system` 等 allowlist。
- `templateSafety`：对 `capabilities.add: [ALL]`、`privileged: true`、`hostNetwork: true`、`hostPath` 给出 warning。
- `imageValues`：对 scalar `.Values.image` 用法给出 warning，推荐结构化 image values。
- `secretScan`：对疑似提交的 secret 内容给出 warning。
- `installTemplateMutation`：安装脚本复制文件到 chart templates 时给出 warning。
- `helmRender`：本机存在 `helm` 时运行 `helm lint` 和 `helm template`。

## 严重级别策略

通用规则只把通常意味着 chart 本身不可信或不合法的问题作为失败：

- 非 vendored chart 的 `Chart.yaml` 基础字段非法
- 非 vendored chart 缺少 `values.yaml`
- 启用 Helm 渲染时 `helm lint` 或 `helm template` 失败

可移植性、风格和安全加固类问题默认只给 warning。例如硬编码 namespace、scalar image values、hostPath、hostNetwork、privileged container、疑似 secret、标准 label 缺口等。

## 明确不做的事

通用基线不要求：

- `<chart>-values.yaml` override 文件
- Sealos `helm_default_values` 集成
- Sealos `/root/.sealos/cloud/scripts/tools.sh`
- 固定的安装脚本布局
- 强制存在 `values.schema.json`
- 除标准 label warning 之外的固定 helper 命名方案

如果这些要求属于某个项目的发布契约，应通过项目专属 ruleset 追加。
