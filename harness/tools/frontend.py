from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import threading
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from harness.tools.base import tool

from harness.protocol.tools import build_tool_error, build_tool_success
from harness.schema.frontend_schema import ReviewFrontendInputSchema, ReviewFrontendResponseSchema
from harness.security import (
    format_display_path,
    get_working_directory,
    get_workspace_root,
    resolve_path,
)


VOID_HTML_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
HTML_LINK_PATTERN = re.compile(r"""<link[^>]+href=["']([^"']+)["']""", re.IGNORECASE)
HTML_SCRIPT_PATTERN = re.compile(r"""<script[^>]+src=["']([^"']+)["']""", re.IGNORECASE)
CSS_IMPORT_PATTERN = re.compile(r"""@import\s+(?:url\()?\s*["']([^"']+)["']""", re.IGNORECASE)
JS_IMPORT_PATTERN = re.compile(
    r"""import\s+(?:[^"'`\n]+?\s+from\s+)?["']([^"']+)["']""",
    re.IGNORECASE,
)
PREVIEW_HOST = "127.0.0.1"
PREVIEW_PORT_SPAN = 20
NODE_CHECK_TIMEOUT_SECONDS = 8
GENERIC_STACK = "generic"
VITE_VUE_STACK = "vite_vue"
VITE_REACT_STACK = "vite_react"

_preview_lock = threading.Lock()
_preview_servers: dict[str, dict[str, Any]] = {}


class _HtmlStructureValidator(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.issues: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() not in VOID_HTML_TAGS:
            self.stack.append(tag.lower())

    def handle_endtag(self, tag: str) -> None:
        normalized_tag = tag.lower()
        if not self.stack:
            self.issues.append(f"Unexpected closing tag </{normalized_tag}>.")
            return

        if self.stack[-1] == normalized_tag:
            self.stack.pop()
            return

        if normalized_tag in self.stack:
            while self.stack and self.stack[-1] != normalized_tag:
                missing_tag = self.stack.pop()
                self.issues.append(
                    f"Tag <{missing_tag}> appears to be missing its closing tag."
                )
            if self.stack and self.stack[-1] == normalized_tag:
                self.stack.pop()
            return

        self.issues.append(f"Unexpected closing tag </{normalized_tag}>.")

    def close(self) -> None:
        super().close()
        while self.stack:
            missing_tag = self.stack.pop()
            self.issues.append(
                f"Tag <{missing_tag}> appears to be missing its closing tag."
            )


def _is_local_asset(reference: str) -> bool:
    if not reference.strip():
        return False
    if reference.startswith(
        ("http://", "https://", "//", "data:", "mailto:", "javascript:")
    ):
        return False
    return True


def _strip_fragment_and_query(reference: str) -> str:
    parsed = urlparse(reference)
    return parsed.path


def _normalize_local_reference(reference: str) -> str:
    return _strip_fragment_and_query(reference).lstrip("/")


def _check_balanced_pairs(text: str, pairs: list[tuple[str, str]]) -> list[str]:
    issues: list[str] = []
    for opening_char, closing_char in pairs:
        balance = 0
        for current_char in text:
            if current_char == opening_char:
                balance += 1
            elif current_char == closing_char:
                balance -= 1
            if balance < 0:
                issues.append(
                    f"Unbalanced {opening_char}{closing_char}: found closing '{closing_char}' before opening '{opening_char}'."
                )
                break
        if balance > 0:
            issues.append(
                f"Unbalanced {opening_char}{closing_char}: missing {balance} closing '{closing_char}' character(s)."
            )
    return issues


def _check_quote_balance(text: str) -> list[str]:
    single_quotes = 0
    double_quotes = 0
    escaped = False
    for current_char in text:
        if escaped:
            escaped = False
            continue
        if current_char == "\\":
            escaped = True
            continue
        if current_char == "'":
            single_quotes ^= 1
        elif current_char == '"':
            double_quotes ^= 1

    issues: list[str] = []
    if single_quotes:
        issues.append("Possible unmatched single quote detected.")
    if double_quotes:
        issues.append("Possible unmatched double quote detected.")
    return issues


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _read_json_file(path: Path) -> dict[str, Any]:
    try:
        return json.loads(_read_text(path))
    except Exception:
        return {}


def _validate_html_file(html_path: Path) -> tuple[list[str], list[str], list[str]]:
    content = _read_text(html_path)
    validator = _HtmlStructureValidator()
    validator.feed(content)
    validator.close()

    issues = list(validator.issues)
    if "<!DOCTYPE html" not in content and "<!doctype html" not in content.lower():
        issues.append("Missing <!DOCTYPE html> declaration.")
    if "<html" not in content.lower():
        issues.append("Missing <html> root tag.")
    if "<body" not in content.lower():
        issues.append("Missing <body> tag.")

    css_references = [
        _normalize_local_reference(match)
        for match in HTML_LINK_PATTERN.findall(content)
        if _is_local_asset(match)
    ]
    js_references = [
        _normalize_local_reference(match)
        for match in HTML_SCRIPT_PATTERN.findall(content)
        if _is_local_asset(match)
    ]
    return issues, css_references, js_references


def _validate_css_file(css_path: Path) -> list[str]:
    content = _read_text(css_path)
    issues = []
    issues.extend(_check_balanced_pairs(content, [("{", "}"), ("(", ")"), ("[", "]")]))

    if content.count("/*") != content.count("*/"):
        issues.append("Unbalanced CSS block comments detected.")

    for reference in CSS_IMPORT_PATTERN.findall(content):
        if not _is_local_asset(reference):
            continue
        imported_path = (
            css_path.parent / _normalize_local_reference(reference)
        ).resolve(strict=False)
        if not imported_path.exists():
            issues.append(f"Referenced CSS import not found: {reference}")

    return issues


def _validate_js_file(js_path: Path) -> list[str]:
    node_path = shutil.which("node")
    if node_path and js_path.suffix.lower() in {".js", ".mjs", ".cjs"}:
        completed = subprocess.run(
            [node_path, "--check", str(js_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=NODE_CHECK_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode == 0:
            return []
        error_text = (completed.stderr or completed.stdout).strip()
        return [error_text or f"node --check failed for {js_path.name}."]

    content = _read_text(js_path)
    issues = []
    issues.extend(_check_balanced_pairs(content, [("{", "}"), ("(", ")"), ("[", "]")]))
    issues.extend(_check_quote_balance(content))
    if js_path.suffix.lower() in {".jsx", ".tsx"}:
        issues.append(
            f"{js_path.suffix} syntax was checked with a lightweight fallback because node --check does not validate JSX/TSX directly."
        )
    elif shutil.which("node") is None:
        issues.append(
            "Node.js is not available, so JavaScript syntax check used a lightweight fallback."
        )
    return issues


def _find_file_by_candidates(base_directory: Path, candidates: list[str]) -> Path | None:
    for candidate in candidates:
        path = (base_directory / candidate).resolve(strict=False)
        if path.exists() and path.is_file():
            return path
    return None


def _extract_local_js_imports(js_path: Path) -> list[str]:
    imports: list[str] = []
    for reference in JS_IMPORT_PATTERN.findall(_read_text(js_path)):
        if not _is_local_asset(reference):
            continue
        normalized_reference = _normalize_local_reference(reference)
        if normalized_reference:
            imports.append(normalized_reference)
    return imports


def _resolve_import_path(js_path: Path, reference: str) -> Path:
    return (js_path.parent / reference).resolve(strict=False)


def _detect_frontend_stack(working_directory: Path) -> tuple[str, list[str]]:
    evidence: list[str] = []
    package_json_path = working_directory / "package.json"
    package_json = _read_json_file(package_json_path) if package_json_path.exists() else {}
    dependencies = package_json.get("dependencies", {})
    dev_dependencies = package_json.get("devDependencies", {})
    package_names = {str(name).lower() for name in {**dependencies, **dev_dependencies}}

    has_vite_config = any(
        (working_directory / filename).exists()
        for filename in ("vite.config.js", "vite.config.ts", "vite.config.mjs", "vite.config.cjs")
    )
    has_vite = "vite" in package_names or has_vite_config
    has_vue = "vue" in package_names
    has_react = "react" in package_names or "react-dom" in package_names

    if has_vite:
        evidence.append("Detected Vite configuration or dependency.")
    if has_vue:
        evidence.append("Detected Vue dependency.")
    if has_react:
        evidence.append("Detected React dependency.")

    if has_vite and has_vue:
        return VITE_VUE_STACK, evidence
    if has_vite and has_react:
        return VITE_REACT_STACK, evidence
    return GENERIC_STACK, evidence


def _is_port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((PREVIEW_HOST, port))
        except OSError:
            return False
    return True


def _start_preview_server(
    directory: Path, preferred_port: int
) -> tuple[bool, int | None, str]:
    directory_key = str(directory.resolve())

    with _preview_lock:
        existing_server = _preview_servers.get(directory_key)
        if existing_server is not None:
            return True, int(existing_server["port"]), "reused_existing_server"

        selected_port: int | None = None
        for port in range(preferred_port, preferred_port + PREVIEW_PORT_SPAN):
            if _is_port_available(port):
                selected_port = port
                break

        if selected_port is None:
            return False, None, "no_available_preview_port"

        handler = partial(SimpleHTTPRequestHandler, directory=str(directory))
        try:
            server = ThreadingHTTPServer((PREVIEW_HOST, selected_port), handler)
        except OSError:
            return False, None, "preview_server_bind_failed"

        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        _preview_servers[directory_key] = {
            "port": selected_port,
            "server": server,
            "thread": thread,
        }

    return True, selected_port, "started_new_server"


def _review_generic_frontend(entry_path: Path) -> dict[str, Any]:
    missing_assets: list[str] = []
    checked_css_paths: list[Path] = []
    checked_js_paths: list[Path] = []

    html_issues, css_references, js_references = _validate_html_file(entry_path)

    for reference in css_references:
        css_path = (entry_path.parent / reference).resolve(strict=False)
        if css_path.exists() and css_path.is_file():
            checked_css_paths.append(css_path)
        else:
            missing_assets.append(f"Missing CSS asset: {reference}")

    for reference in js_references:
        js_path = (entry_path.parent / reference).resolve(strict=False)
        if js_path.exists() and js_path.is_file():
            checked_js_paths.append(js_path)
        else:
            missing_assets.append(f"Missing JS asset: {reference}")

    warnings: list[str] = []
    if not checked_css_paths:
        warnings.append("No local CSS asset linked from the entry HTML file.")
    if not checked_js_paths:
        warnings.append("No local JS asset linked from the entry HTML file.")

    return {
        "html_issues": html_issues,
        "missing_assets": missing_assets,
        "checked_css_paths": checked_css_paths,
        "checked_js_paths": checked_js_paths,
        "warnings": warnings,
        "stack_notes": [
            "Used generic frontend review rules because no supported framework stack was detected."
        ],
    }


def _review_vite_frontend(entry_path: Path, stack_name: str) -> dict[str, Any]:
    html_issues, css_references, js_references = _validate_html_file(entry_path)
    missing_assets: list[str] = []
    checked_css_paths: list[Path] = []
    checked_js_paths: list[Path] = []
    checked_additional_files: list[Path] = []
    warnings: list[str] = []
    stack_notes = [
        "Detected a Vite-based project. CSS may be imported from JS/TS entry files or framework single-file components, so missing direct CSS links in index.html are not treated as errors."
    ]

    for reference in css_references:
        css_path = (entry_path.parent / reference).resolve(strict=False)
        if css_path.exists() and css_path.is_file():
            checked_css_paths.append(css_path)
        else:
            missing_assets.append(f"Missing CSS asset: {reference}")

    for reference in js_references:
        js_path = (entry_path.parent / reference).resolve(strict=False)
        if js_path.exists() and js_path.is_file():
            checked_js_paths.append(js_path)
        else:
            missing_assets.append(f"Missing JS asset: {reference}")

    if not checked_js_paths:
        fallback_entry = _find_file_by_candidates(
            entry_path.parent,
            [
                "src/main.js",
                "src/main.ts",
                "src/main.jsx",
                "src/main.tsx",
            ],
        )
        if fallback_entry is not None:
            checked_js_paths.append(fallback_entry)
            stack_notes.append(
                f"No direct JS entry was linked from index.html, so the review fell back to {fallback_entry.relative_to(entry_path.parent).as_posix()}."
            )
        else:
            missing_assets.append(
                "Could not find a Vite entry module such as src/main.js, src/main.ts, src/main.jsx, or src/main.tsx."
            )

    root_component_candidates = (
        ["src/App.vue"] if stack_name == VITE_VUE_STACK else ["src/App.jsx", "src/App.tsx", "src/App.js", "src/App.ts"]
    )
    root_component = _find_file_by_candidates(entry_path.parent, root_component_candidates)
    if root_component is not None:
        checked_additional_files.append(root_component)
    else:
        warnings.append(
            "Could not find the expected root component file for the detected Vite stack."
        )

    for js_path in list(checked_js_paths):
        for reference in _extract_local_js_imports(js_path):
            imported_path = _resolve_import_path(js_path, reference)
            if imported_path.suffix.lower() in {".css"}:
                if imported_path.exists() and imported_path.is_file():
                    checked_css_paths.append(imported_path)
                else:
                    missing_assets.append(
                        f"Missing imported stylesheet: {format_display_path(imported_path)}"
                    )
            elif imported_path.suffix.lower() in {".vue", ".jsx", ".tsx", ".js", ".ts"}:
                if imported_path.exists() and imported_path.is_file():
                    checked_additional_files.append(imported_path)
                else:
                    missing_assets.append(
                        f"Missing imported module: {format_display_path(imported_path)}"
                    )

    unique_css_paths = list(dict.fromkeys(checked_css_paths))
    unique_js_paths = list(dict.fromkeys(checked_js_paths))
    unique_additional_files = list(dict.fromkeys(checked_additional_files))

    return {
        "html_issues": html_issues,
        "missing_assets": missing_assets,
        "checked_css_paths": unique_css_paths,
        "checked_js_paths": unique_js_paths,
        "checked_additional_files": unique_additional_files,
        "warnings": warnings,
        "stack_notes": stack_notes,
    }


def _review_frontend_by_stack(entry_path: Path, stack_name: str) -> dict[str, Any]:
    if stack_name in {VITE_VUE_STACK, VITE_REACT_STACK}:
        return _review_vite_frontend(entry_path, stack_name)
    return _review_generic_frontend(entry_path)


@tool(args_schema=ReviewFrontendInputSchema)
def review_frontend_tool(
    entry_file: str = "index.html",
    preview_port: int = 8000,
    start_preview: bool = True,
) -> str:
    """Review a frontend project with layered checks: generic static checks plus stack-aware rules for Vite+Vue and Vite+React."""
    workspace_root = get_workspace_root().resolve()
    working_directory = get_working_directory().resolve()
    entry_path = resolve_path(entry_file)

    if not entry_path.exists():
        return build_tool_error(
            "review_frontend",
            "entry_file_not_found",
            response_schema=ReviewFrontendResponseSchema,
            entry_file=entry_file,
            retryable=False,
            suggested_action="verify_entry_file_path",
        )

    if not entry_path.is_file():
        return build_tool_error(
            "review_frontend",
            "entry_file_not_a_file",
            response_schema=ReviewFrontendResponseSchema,
            entry_file=entry_file,
            retryable=False,
            suggested_action="verify_entry_file_path",
        )

    stack_name, stack_evidence = _detect_frontend_stack(working_directory)
    review_result = _review_frontend_by_stack(entry_path, stack_name)

    css_issues = {
        format_display_path(path): _validate_css_file(path)
        for path in review_result["checked_css_paths"]
    }
    js_issues = {
        format_display_path(path): _validate_js_file(path)
        for path in review_result["checked_js_paths"]
    }

    flattened_issues: list[str] = []
    flattened_issues.extend(f"HTML: {issue}" for issue in review_result["html_issues"])
    flattened_issues.extend(review_result["missing_assets"])
    for display_path, issues in css_issues.items():
        flattened_issues.extend(f"CSS {display_path}: {issue}" for issue in issues)
    for display_path, issues in js_issues.items():
        flattened_issues.extend(f"JS {display_path}: {issue}" for issue in issues)

    preview_info: dict[str, Any] = {
        "requested": start_preview,
        "started": False,
    }
    if start_preview:
        ok, port, status = _start_preview_server(working_directory, preview_port)
        preview_info["started"] = ok
        preview_info["status"] = status
        if port is not None:
            preview_relative_path = entry_path.relative_to(working_directory).as_posix()
            preview_info["url"] = (
                f"http://{PREVIEW_HOST}:{port}/{preview_relative_path}"
            )
            preview_info["port"] = port

    checked_files = [
        format_display_path(entry_path),
        *[
            format_display_path(path)
            for path in review_result["checked_css_paths"]
        ],
        *[
            format_display_path(path)
            for path in review_result["checked_js_paths"]
        ],
        *[
            format_display_path(path)
            for path in review_result.get("checked_additional_files", [])
        ],
    ]
    checked_files = list(dict.fromkeys(checked_files))

    return build_tool_success(
        "review_frontend",
        response_schema=ReviewFrontendResponseSchema,
        workspace_root=str(workspace_root),
        working_directory=str(working_directory),
        entry_file=format_display_path(entry_path),
        detected_stack=stack_name,
        stack_evidence=stack_evidence,
        stack_notes=review_result["stack_notes"],
        checked_files=checked_files,
        issues=flattened_issues,
        warnings=review_result["warnings"],
        preview=preview_info,
        summary=(
            "Frontend review passed with no obvious issues under the detected stack rules."
            if not flattened_issues
            else "Frontend review found issues. Fix them and rerun review_frontend_tool."
        ),
        ok=len(flattened_issues) == 0,
        retryable=True if flattened_issues else None,
        suggested_action=(
            "fix_reported_frontend_issues_then_rerun_review"
            if flattened_issues
            else None
        ),
    )
