from __future__ import annotations

import argparse
import dataclasses
import fnmatch
import importlib.resources
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Iterable


SEVERITY_ORDER = {"INFO": 0, "WARN": 1, "ERROR": 2}
DEFAULT_RULESET_NAME = "helm-generic.yaml"
GENERIC_ENABLED_RULES = {
    "chartMetadata",
    "chartFiles",
    "standardLabels",
    "hardcodedNamespaces",
    "templateSafety",
    "imageValues",
    "secretScan",
    "installTemplateMutation",
    "helmRender",
}


@dataclasses.dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    path: Path
    message: str
    line: int | None = None

    def sort_key(self) -> tuple[int, str, int, str]:
        return (
            SEVERITY_ORDER.get(self.severity, 99),
            self.path.as_posix(),
            self.line or 0,
            self.code,
        )


@dataclasses.dataclass
class Ruleset:
    strict_charts: list[str]
    vendored_charts: list[str]
    allowed_hardcoded_namespaces: set[str]
    install_script_names: set[str]
    enabled_rules: set[str]
    hardcoded_namespace_severity: str
    scalar_image_severity: str

    def enabled(self, rule: str) -> bool:
        return rule in self.enabled_rules


@dataclasses.dataclass
class Chart:
    path: Path
    rel_path: Path
    name: str
    strict: bool
    vendored: bool


@dataclasses.dataclass
class HelmDefaultValuesCall:
    component: str
    values_file: str
    source_file: str
    script: Path
    line_no: int


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="helm-chart-lint")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="check Helm charts")
    check_parser.add_argument("--root", required=True, help="repository or project root to scan")
    check_parser.add_argument("--ruleset", help="ruleset YAML file")
    check_parser.add_argument("--format", choices=["text", "json"], default="text")
    check_parser.add_argument("--strict-warnings", action="store_true", help="return non-zero on warnings")
    check_parser.add_argument("--no-helm", action="store_true", help="skip helm lint/template")

    args = parser.parse_args(argv)
    if args.command == "check":
        return check(args)
    parser.error(f"unknown command: {args.command}")
    return 2


def check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"error: --root is not a directory: {root}", file=sys.stderr)
        return 2

    ruleset_path = Path(args.ruleset).resolve() if args.ruleset else None
    ruleset = load_ruleset(ruleset_path) if ruleset_path else default_ruleset()

    findings: list[Finding] = []
    charts = discover_charts(root, ruleset)
    if not charts:
        findings.append(Finding("WARN", "NO_CHARTS", root, "no Helm charts found"))

    helm_path = shutil.which("helm")
    should_run_helm = ruleset.enabled("helmRender") and not args.no_helm
    if not helm_path and should_run_helm:
        findings.append(Finding("WARN", "HELM_NOT_FOUND", root, "helm executable not found; skipped helm lint/template"))

    helm_calls = collect_helm_default_values_calls(root, ruleset, findings)
    calls_by_source = {normalize_rel_path(call.source_file) for call in helm_calls}

    for chart in charts:
        if ruleset.enabled("chartMetadata"):
            findings.extend(check_chart_metadata(chart))
        if has_chart_file_rules(ruleset):
            findings.extend(check_chart_files(chart, ruleset))
        if ruleset.enabled("standardLabels") or ruleset.enabled("strictHelpers"):
            findings.extend(check_chart_helpers(chart, ruleset))
        if has_template_rules(ruleset):
            findings.extend(check_chart_templates(chart, ruleset))
        findings.extend(check_chart_values_integration(chart, ruleset, calls_by_source))
        if helm_path and should_run_helm:
            findings.extend(run_helm_checks(chart, helm_path))

    if ruleset.enabled("helmDefaultValues"):
        findings.extend(check_helm_default_values_calls(root, helm_calls))

    emit_findings(findings, root, args.format)

    has_errors = any(f.severity == "ERROR" for f in findings)
    has_warnings = any(f.severity == "WARN" for f in findings)
    if has_errors or (args.strict_warnings and has_warnings):
        return 1
    return 0


def default_ruleset() -> Ruleset:
    path = default_ruleset_path()
    if path.is_file():
        return load_ruleset(path)
    try:
        text = (
            importlib.resources.files("helm_chart_lint")
            .joinpath("rulesets", DEFAULT_RULESET_NAME)
            .read_text(encoding="utf-8")
        )
    except FileNotFoundError:
        return fallback_generic_ruleset()
    return ruleset_from_data(parse_simple_yaml(text))


def default_ruleset_path() -> Path:
    return Path(__file__).resolve().parents[2] / "rulesets" / DEFAULT_RULESET_NAME


def fallback_generic_ruleset() -> Ruleset:
    return Ruleset(
        strict_charts=[],
        vendored_charts=[],
        allowed_hardcoded_namespaces={"kube-system"},
        install_script_names=set(),
        enabled_rules=set(GENERIC_ENABLED_RULES),
        hardcoded_namespace_severity="WARN",
        scalar_image_severity="WARN",
    )


def load_ruleset(path: Path) -> Ruleset:
    if not path.is_file():
        raise SystemExit(f"ruleset not found: {path}")
    data = parse_simple_yaml(path.read_text(encoding="utf-8"))
    return ruleset_from_data(data)


def ruleset_from_data(data: dict[str, object]) -> Ruleset:
    return Ruleset(
        strict_charts=list(data.get("strictCharts", [])),
        vendored_charts=list(data.get("vendoredCharts", [])),
        allowed_hardcoded_namespaces=set(data.get("allowedHardcodedNamespaces", [])),
        install_script_names=set(data.get("installScriptNames", [])),
        enabled_rules=set(data.get("enabledRules", [])),
        hardcoded_namespace_severity=normalize_severity(str(data.get("hardcodedNamespaceSeverity", "WARN"))),
        scalar_image_severity=normalize_severity(str(data.get("scalarImageSeverity", "WARN"))),
    )


def parse_simple_yaml(text: str) -> dict[str, object]:
    result: dict[str, object] = {}
    current_key: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if not line.startswith(" ") and ":" in line:
            key, value = line.split(":", 1)
            current_key = key.strip()
            value = value.strip()
            if not value:
                result[current_key] = []
            else:
                result[current_key] = parse_yaml_scalar(value)
                current_key = None
            continue
        if current_key and line.strip().startswith("- "):
            value = line.strip()[2:].strip()
            if not isinstance(result[current_key], list):
                raise SystemExit(f"unsupported ruleset YAML list under scalar: {raw_line}")
            result[current_key].append(str(parse_yaml_scalar(value)))
            continue
        raise SystemExit(f"unsupported ruleset YAML line: {raw_line}")
    return result


def parse_yaml_scalar(value: str) -> object:
    value = value.strip().strip("\"'")
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    return value


def normalize_severity(value: str) -> str:
    normalized = value.strip().upper()
    if normalized not in SEVERITY_ORDER:
        raise SystemExit(f"unsupported severity in ruleset: {value}")
    return normalized


def discover_charts(root: Path, ruleset: Ruleset) -> list[Chart]:
    charts: list[Chart] = []
    for chart_yaml in sorted(root.rglob("Chart.yaml")):
        if should_skip_path(chart_yaml):
            continue
        chart_dir = chart_yaml.parent
        rel_path = chart_dir.relative_to(root)
        name = chart_dir.name
        metadata = read_yaml_mapping(chart_yaml)
        if isinstance(metadata.get("name"), str):
            name = str(metadata["name"])
        strict = matches_any(rel_path, ruleset.strict_charts)
        vendored = matches_any(rel_path, ruleset.vendored_charts)
        if vendored:
            strict = False
        charts.append(Chart(chart_dir, rel_path, name, strict, vendored))
    return charts


def should_skip_path(path: Path) -> bool:
    parts = set(path.parts)
    return any(part in parts for part in {".git", ".hg", ".svn", "node_modules", ".terraform"})


def matches_any(rel_path: Path, patterns: Iterable[str]) -> bool:
    value = rel_path.as_posix()
    return any(fnmatch.fnmatch(value, pattern) for pattern in patterns)


def check_chart_metadata(chart: Chart) -> list[Finding]:
    findings: list[Finding] = []
    chart_yaml = chart.path / "Chart.yaml"
    metadata = read_yaml_mapping(chart_yaml)
    api_version = metadata.get("apiVersion")
    chart_type = metadata.get("type")
    version = metadata.get("version")
    app_version = metadata.get("appVersion")

    if api_version != "v2":
        severity = "WARN" if chart.vendored else "ERROR"
        findings.append(Finding(severity, "CHART_API_VERSION", chart_yaml, "Chart.yaml should use apiVersion: v2"))
    if chart.strict and chart_type != "application":
        findings.append(Finding("WARN", "CHART_TYPE", chart_yaml, "first-party chart should set type: application"))
    if not isinstance(version, str) or not re.match(r"^\d+\.\d+\.\d+([+-][0-9A-Za-z.-]+)?$", version):
        severity = "WARN" if chart.vendored else "ERROR"
        findings.append(Finding(severity, "CHART_VERSION", chart_yaml, "chart version should be SemVer"))
    if chart.strict and app_version is None:
        findings.append(Finding("WARN", "CHART_APP_VERSION", chart_yaml, "first-party chart should set appVersion"))
    return findings


def check_chart_files(chart: Chart, ruleset: Ruleset) -> list[Finding]:
    findings: list[Finding] = []
    if not (chart.path / "values.yaml").is_file():
        severity = "WARN" if chart.vendored else "ERROR"
        findings.append(Finding(severity, "VALUES_MISSING", chart.path, "chart should include values.yaml"))
    if not chart.strict:
        return findings

    if ruleset.enabled("sealosPackageValues"):
        override = chart.path / f"{chart.name}-values.yaml"
        fallback_override = chart.path / f"{chart.path.name}-values.yaml"
        if not override.is_file() and not fallback_override.is_file():
            findings.append(Finding("ERROR", "SEALOS_VALUES_MISSING", chart.path, "first-party chart should include <chart>-values.yaml"))
    if ruleset.enabled("strictHelpers") and not (chart.path / "templates" / "_helpers.tpl").is_file():
        findings.append(Finding("ERROR", "HELPERS_MISSING", chart.path, "first-party chart should include templates/_helpers.tpl"))
    if ruleset.enabled("valuesSchema") and not (chart.path / "values.schema.json").is_file():
        findings.append(Finding("WARN", "SCHEMA_MISSING", chart.path, "first-party chart should include values.schema.json"))
    return findings


def has_chart_file_rules(ruleset: Ruleset) -> bool:
    return (
        ruleset.enabled("chartFiles")
        or ruleset.enabled("sealosPackageValues")
        or ruleset.enabled("strictHelpers")
        or ruleset.enabled("valuesSchema")
    )


def check_chart_helpers(chart: Chart, ruleset: Ruleset) -> list[Finding]:
    helpers = chart.path / "templates" / "_helpers.tpl"
    if not helpers.is_file():
        return []

    findings: list[Finding] = []
    text = helpers.read_text(encoding="utf-8", errors="replace")
    helper_prefixes = [chart.name, chart.path.name]
    required_suffixes = ["name", "fullname", "chart", "selectorLabels", "labels"]
    if chart.strict and ruleset.enabled("strictHelpers"):
        for suffix in required_suffixes:
            if not any(f'define "{prefix}.{suffix}"' in text for prefix in helper_prefixes):
                findings.append(Finding("ERROR", "HELPER_MISSING", helpers, f"missing helper definition for *.{suffix}"))
    if ruleset.enabled("standardLabels") and ("app.kubernetes.io/name" not in text or "app.kubernetes.io/instance" not in text):
        severity = "WARN"
        if chart.strict and ruleset.enabled("strictHelpers") and not chart.vendored:
            severity = "ERROR"
        findings.append(Finding(severity, "STANDARD_LABELS_MISSING", helpers, "helpers should define standard app.kubernetes.io labels"))
    return findings


def check_chart_values_integration(chart: Chart, ruleset: Ruleset, calls_by_source: set[str]) -> list[Finding]:
    if not chart.strict or not ruleset.enabled("sealosPackageValues"):
        return []
    findings: list[Finding] = []
    for values_file in chart.path.glob("*-values.y*ml"):
        rel_source = normalize_rel_path(values_file.as_posix())
        # calls_by_source stores paths relative to component version directories, so match by suffix.
        if not any(call_source.endswith(rel_source.split("/", 2)[-1]) or rel_source.endswith(call_source) for call_source in calls_by_source):
            findings.append(Finding("WARN", "SEALOS_VALUES_NOT_REFERENCED", values_file, "Sealos override values file may not be referenced by helm_default_values"))
    return findings


def check_chart_templates(chart: Chart, ruleset: Ruleset) -> list[Finding]:
    findings: list[Finding] = []
    scan_roots = [chart.path / "templates", chart.path / "crds"]
    for scan_root in scan_roots:
        if not scan_root.exists():
            continue
        for file_path in sorted(scan_root.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.suffix not in {".yaml", ".yml", ".tpl", ".txt"}:
                continue
            if should_skip_path(file_path) or is_inside_nested_chart(chart.path, file_path):
                continue
            text = file_path.read_text(encoding="utf-8", errors="replace")
            findings.extend(check_template_text(chart, file_path, text, ruleset))

    for file_path in sorted(chart.path.glob("*-values.y*ml")) + [chart.path / "values.yaml"]:
        if not file_path.is_file():
            continue
        text = file_path.read_text(encoding="utf-8", errors="replace")
        findings.extend(check_values_text(chart, file_path, text, ruleset))
    return findings


def has_template_rules(ruleset: Ruleset) -> bool:
    return any(
        ruleset.enabled(rule)
        for rule in [
            "hardcodedNamespaces",
            "templateSafety",
            "imageValues",
            "secretScan",
        ]
    )


def is_inside_nested_chart(chart_root: Path, file_path: Path) -> bool:
    for parent in file_path.parents:
        if parent == chart_root:
            return False
        if parent == parent.parent:
            return False
        if (parent / "Chart.yaml").is_file():
            return True
    return False


def check_template_text(chart: Chart, path: Path, text: str, ruleset: Ruleset) -> list[Finding]:
    findings: list[Finding] = []
    lines = text.splitlines()
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        namespace_match = re.match(r"namespace:\s*([A-Za-z0-9._-]+)\s*$", stripped)
        if ruleset.enabled("hardcodedNamespaces") and namespace_match:
            namespace = namespace_match.group(1)
            if namespace not in ruleset.allowed_hardcoded_namespaces:
                severity = "WARN" if chart.vendored else ruleset.hardcoded_namespace_severity
                findings.append(Finding(severity, "HARDCODED_NAMESPACE", path, f"avoid hard-coded namespace '{namespace}' in chart templates", idx))
        if re.search(r"capabilities:\s*$", stripped):
            continue
        if ruleset.enabled("templateSafety") and is_capability_add_all(lines, idx):
            findings.append(Finding("WARN", "BROAD_CAPABILITIES", path, "avoid adding Linux capability ALL by default", idx))
        if ruleset.enabled("templateSafety") and re.match(r"privileged:\s*true\b", stripped):
            findings.append(Finding("WARN", "PRIVILEGED_TRUE", path, "privileged: true must be gated and documented", idx))
        if ruleset.enabled("templateSafety") and re.match(r"hostNetwork:\s*true\b", stripped):
            findings.append(Finding("WARN", "HOST_NETWORK_TRUE", path, "hostNetwork: true must be gated and documented", idx))
        if ruleset.enabled("templateSafety") and re.match(r"path:\s*/", stripped) and nearby_contains(lines, idx, "hostPath", window=4):
            findings.append(Finding("WARN", "HOST_PATH", path, "hostPath usage must be gated and documented", idx))
        if ruleset.enabled("imageValues") and re.search(r"image:\s*{{\s*\.Values\.image\s*}}", stripped):
            severity = "WARN" if chart.vendored else ruleset.scalar_image_severity
            findings.append(Finding(severity, "SCALAR_IMAGE_VALUE", path, "prefer structured image values over .Values.image scalar", idx))
        if ruleset.enabled("secretScan") and looks_like_secret_line(stripped):
            findings.append(Finding("WARN", "POSSIBLE_SECRET", path, "possible secret material committed in chart file", idx))
    return findings


def check_values_text(chart: Chart, path: Path, text: str, ruleset: Ruleset) -> list[Finding]:
    findings: list[Finding] = []
    lines = text.splitlines()
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if ruleset.enabled("templateSafety") and is_capability_add_all(lines, idx):
            findings.append(Finding("WARN", "BROAD_CAPABILITIES", path, "avoid adding Linux capability ALL by default", idx))
        if ruleset.enabled("templateSafety") and re.match(r"privileged:\s*true\b", stripped):
            findings.append(Finding("WARN", "PRIVILEGED_TRUE", path, "privileged: true must be gated and documented", idx))
        if ruleset.enabled("templateSafety") and re.match(r"hostNetwork:\s*true\b", stripped):
            findings.append(Finding("WARN", "HOST_NETWORK_TRUE", path, "hostNetwork: true must be gated and documented", idx))
        if ruleset.enabled("templateSafety") and re.match(r"path:\s*/", stripped) and nearby_contains(lines, idx, "hostPath", window=4):
            findings.append(Finding("WARN", "HOST_PATH", path, "hostPath usage must be gated and documented", idx))
        if ruleset.enabled("secretScan") and looks_like_secret_line(stripped):
            findings.append(Finding("WARN", "POSSIBLE_SECRET", path, "possible secret material committed in chart file", idx))
    return findings


def nearby_contains(lines: list[str], one_based_line: int, needle: str, window: int) -> bool:
    start = max(0, one_based_line - 1 - window)
    end = min(len(lines), one_based_line - 1 + window + 1)
    return any(needle in line for line in lines[start:end])


def is_capability_add_all(lines: list[str], one_based_line: int) -> bool:
    line = lines[one_based_line - 1]
    if not re.search(r"-\s*ALL\s*$", line.strip()):
        return False
    current_indent = leading_spaces(line)
    saw_add = False
    for prev in reversed(lines[max(0, one_based_line - 10) : one_based_line - 1]):
        stripped = prev.strip()
        if not stripped:
            continue
        indent = leading_spaces(prev)
        if stripped.startswith("drop:"):
            return False
        if stripped.startswith("add:"):
            saw_add = True
            continue
        if saw_add and stripped.startswith("capabilities:"):
            return True
        if saw_add and indent < current_indent and re.match(r"[A-Za-z0-9_-]+:", stripped):
            return False
    return False


def leading_spaces(value: str) -> int:
    return len(value) - len(value.lstrip(" "))


def looks_like_secret_line(line: str) -> bool:
    if "BEGIN " in line and ("PRIVATE KEY" in line or "CERTIFICATE" in line):
        return True
    if re.search(r"(?i)(password|token|secretKey|accessKey|privateKey):\s*['\"]?[A-Za-z0-9+/=_-]{16,}", line):
        if any(placeholder in line.lower() for placeholder in ["changeme", "example", "placeholder", "<", "{{"]):
            return False
        return True
    return False


def collect_helm_default_values_calls(root: Path, ruleset: Ruleset, findings: list[Finding]) -> list[HelmDefaultValuesCall]:
    calls: list[HelmDefaultValuesCall] = []
    for script in sorted(root.rglob("*.sh")):
        if should_skip_path(script):
            continue
        if not is_install_script(script, ruleset):
            continue
        text = script.read_text(encoding="utf-8", errors="replace")
        if "helm upgrade" in text or "helm_default_values" in text:
            findings.extend(check_install_script_basics(script, text, ruleset))
        for line_no, line in enumerate(text.splitlines(), start=1):
            call = parse_helm_default_values_line(line, script, line_no)
            if call:
                calls.append(call)
    return calls


def is_install_script(script: Path, ruleset: Ruleset) -> bool:
    if script.name in ruleset.install_script_names:
        return True
    if (
        ruleset.enabled("installTemplateMutation")
        or ruleset.enabled("sealosInstallScripts")
        or ruleset.enabled("helmDefaultValues")
        or ruleset.enabled("sealosPackageValues")
    ):
        return "install" in script.name or "entrypoint" in script.name
    return False


def check_install_script_basics(script: Path, text: str, ruleset: Ruleset) -> list[Finding]:
    findings: list[Finding] = []
    if "helm upgrade" not in text and "helm_default_values" not in text:
        return findings
    if ruleset.enabled("sealosInstallScripts") and "/root/.sealos/cloud/scripts/tools.sh" not in text:
        findings.append(Finding("WARN", "TOOLS_SH_NOT_SOURCED", script, "chart install script should source /root/.sealos/cloud/scripts/tools.sh"))
    if ruleset.enabled("sealosInstallScripts") and "ensure_global_values_ready_for_component" not in text:
        findings.append(Finding("WARN", "GLOBAL_VALUES_NOT_ENSURED", script, "chart install script should call ensure_global_values_ready_for_component"))
    if ruleset.enabled("installTemplateMutation") and re.search(r"\bcp\s+(-[A-Za-z]+\s+)?[^#\n]*\btemplates/", text):
        findings.append(Finding("WARN", "INSTALL_MUTATES_TEMPLATES", script, "avoid copying files into chart templates during install"))
    return findings


def parse_helm_default_values_line(line: str, script: Path, line_no: int) -> HelmDefaultValuesCall | None:
    if "helm_default_values " not in line:
        return None
    if any(skip in line for skip in ["declare -f helm_default_values", "helm_default_values()", "function helm_default_values"]):
        return None
    rest = line.split("helm_default_values ", 1)[1]
    rest = rest.split(")", 1)[0]
    rest = rest.split("#", 1)[0]
    rest = rest.replace('"', " ").replace("'", " ")
    parts = rest.split()
    if len(parts) < 3:
        return None
    return HelmDefaultValuesCall(parts[0], parts[1], parts[2], script, line_no)


def check_helm_default_values_calls(root: Path, calls: list[HelmDefaultValuesCall]) -> list[Finding]:
    findings: list[Finding] = []
    for call in calls:
        script_dir = call.script.parent
        component_dir = find_component_version_dir(script_dir)
        source_path = component_dir / call.source_file if component_dir else script_dir / call.source_file
        if not re.match(r"^[A-Za-z0-9._-]+$", call.component):
            findings.append(Finding("ERROR", "HELM_DEFAULT_VALUES_COMPONENT", call.script, "component name should be a safe literal", call.line_no))
        if "/" in call.values_file or not is_values_file_name(call.values_file):
            findings.append(Finding("ERROR", "HELM_DEFAULT_VALUES_TARGET", call.script, "target file must be a *-values.yaml basename", call.line_no))
        if not is_safe_relative_path(call.source_file) or not is_values_file_name(Path(call.source_file).name):
            findings.append(Finding("ERROR", "HELM_DEFAULT_VALUES_SOURCE", call.script, "source file must be a safe relative *-values.yaml path", call.line_no))
        if not source_path.is_file():
            try:
                display = source_path.relative_to(root)
            except ValueError:
                display = source_path
            findings.append(Finding("ERROR", "HELM_DEFAULT_VALUES_SOURCE_MISSING", call.script, f"source values file not found: {display}", call.line_no))
    return findings


def find_component_version_dir(path: Path) -> Path | None:
    current = path
    while current.parent != current:
        if re.match(r"^v?\d+\.\d+", current.name) or current.name in {"v1", "upgrade"} or current.name.endswith("-cloud"):
            return current
        current = current.parent
    return None


def is_values_file_name(value: str) -> bool:
    return value.endswith("-values.yaml") or value.endswith("-values.yml")


def is_safe_relative_path(value: str) -> bool:
    if not value or value.startswith("/") or ".." in Path(value).parts:
        return False
    if "$" in value or "`" in value:
        return False
    return re.match(r"^[A-Za-z0-9._/-]+$", value) is not None


def normalize_rel_path(value: str) -> str:
    return value.replace(os.sep, "/").strip("./")


def run_helm_checks(chart: Chart, helm_path: str) -> list[Finding]:
    findings: list[Finding] = []
    values_files = [chart.path / f"{chart.name}-values.yaml"]
    fallback = chart.path / f"{chart.path.name}-values.yaml"
    if fallback not in values_files:
        values_files.append(fallback)
    values_args: list[str] = []
    for values_file in values_files:
        if values_file.is_file():
            values_args = ["-f", str(values_file)]
            break

    lint_cmd = [helm_path, "lint", str(chart.path), *values_args]
    lint = subprocess.run(lint_cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if lint.returncode != 0:
        findings.append(Finding("ERROR", "HELM_LINT_FAILED", chart.path, first_output_line(lint.stdout, "helm lint failed")))

    release = re.sub(r"[^a-z0-9-]", "-", chart.name.lower()).strip("-") or "release"
    template_cmd = [helm_path, "template", release, str(chart.path), "-n", "helm-chart-lint", *values_args]
    template = subprocess.run(template_cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if template.returncode != 0:
        findings.append(Finding("ERROR", "HELM_TEMPLATE_FAILED", chart.path, first_output_line(template.stdout, "helm template failed")))
    return findings


def first_output_line(output: str, fallback: str) -> str:
    for line in output.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return fallback


def read_yaml_mapping(path: Path) -> dict[str, object]:
    # This lightweight parser handles the simple top-level scalar metadata needed
    # for Chart.yaml without adding a runtime dependency.
    mapping: dict[str, object] = {}
    if not path.is_file():
        return mapping
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line or line.startswith(" ") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip().strip("\"'")
        if value == "":
            continue
        mapping[key.strip()] = value
    return mapping


def emit_findings(findings: list[Finding], root: Path, output_format: str) -> None:
    findings = sorted(findings, key=lambda f: f.sort_key())
    if output_format == "json":
        payload = []
        for finding in findings:
            payload.append(
                {
                    "severity": finding.severity,
                    "code": finding.code,
                    "path": display_path(finding.path, root),
                    "line": finding.line,
                    "message": finding.message,
                }
            )
        print(json.dumps(payload, indent=2))
        return

    counts = {"ERROR": 0, "WARN": 0, "INFO": 0}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
        line = f":{finding.line}" if finding.line else ""
        print(f"{finding.severity} {finding.code} {display_path(finding.path, root)}{line} - {finding.message}")
    print(f"\nSummary: {counts.get('ERROR', 0)} error(s), {counts.get('WARN', 0)} warning(s), {counts.get('INFO', 0)} info item(s)")


def display_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
