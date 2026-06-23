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

from langchain_core.tools import tool

from schema.frontend_schema import ReviewFrontendInputSchema
from utils.cecurity import format_display_path, get_working_directory, get_workspace_root, resolve_path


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
PREVIEW_HOST = "127.0.0.1"
PREVIEW_PORT_SPAN = 20
NODE_CHECK_TIMEOUT_SECONDS = 8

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
                self.issues.append(f"Tag <{missing_tag}> appears to be missing its closing tag.")
            if self.stack and self.stack[-1] == normalized_tag:
                self.stack.pop()
            return

        self.issues.append(f"Unexpected closing tag </{normalized_tag}>.")

    def close(self) -> None:
        super().close()
        while self.stack:
            missing_tag = self.stack.pop()
            self.issues.append(f"Tag <{missing_tag}> appears to be missing its closing tag.")


def _is_local_asset(reference: str) -> bool:
    if not reference.strip():
        return False
    if reference.startswith(("http://", "https://", "//", "data:", "mailto:", "javascript:")):
        return False
    return True


def _strip_fragment_and_query(reference: str) -> str:
    parsed = urlparse(reference)
    return parsed.path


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
                issues.append(f"Unbalanced {opening_char}{closing_char}: found closing '{closing_char}' before opening '{opening_char}'.")
                break
        if balance > 0:
            issues.append(f"Unbalanced {opening_char}{closing_char}: missing {balance} closing '{closing_char}' character(s).")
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


def _validate_html_file(html_path: Path) -> tuple[list[str], list[str], list[str]]:
    content = html_path.read_text(encoding="utf-8")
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
        _strip_fragment_and_query(match)
        for match in HTML_LINK_PATTERN.findall(content)
        if _is_local_asset(match)
    ]
    js_references = [
        _strip_fragment_and_query(match)
        for match in HTML_SCRIPT_PATTERN.findall(content)
        if _is_local_asset(match)
    ]
    return issues, css_references, js_references


def _validate_css_file(css_path: Path) -> list[str]:
    content = css_path.read_text(encoding="utf-8")
    issues = []
    issues.extend(_check_balanced_pairs(content, [("{", "}"), ("(", ")"), ("[", "]")]))

    if content.count("/*") != content.count("*/"):
        issues.append("Unbalanced CSS block comments detected.")

    for reference in CSS_IMPORT_PATTERN.findall(content):
        if not _is_local_asset(reference):
            continue
        imported_path = (css_path.parent / _strip_fragment_and_query(reference)).resolve(strict=False)
        if not imported_path.exists():
            issues.append(f"Referenced CSS import not found: {reference}")

    return issues


def _validate_js_file(js_path: Path) -> list[str]:
    node_path = shutil.which("node")
    if node_path:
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

    content = js_path.read_text(encoding="utf-8")
    issues = []
    issues.extend(_check_balanced_pairs(content, [("{", "}"), ("(", ")"), ("[", "]")]))
    issues.extend(_check_quote_balance(content))
    issues.append("Node.js is not available, so JavaScript syntax check used a lightweight fallback.")
    return issues


def _is_port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((PREVIEW_HOST, port))
        except OSError:
            return False
    return True


def _start_preview_server(directory: Path, preferred_port: int) -> tuple[bool, int | None, str]:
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


def _collect_review_paths(entry_path: Path) -> tuple[list[Path], list[Path], list[str], list[str]]:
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

    return checked_css_paths, checked_js_paths, html_issues, missing_assets


@tool(args_schema=ReviewFrontendInputSchema)
def review_frontend_tool(
    entry_file: str = "index.html",
    preview_port: int = 8000,
    start_preview: bool = True,
) -> str:
    """Review a frontend page: start a local preview, inspect linked assets, and report obvious HTML/CSS/JS issues."""
    workspace_root = get_workspace_root().resolve()
    working_directory = get_working_directory().resolve()
    entry_path = resolve_path(entry_file)

    if not entry_path.exists():
        return json.dumps(
            {
                "ok": False,
                "error": "entry_file_not_found",
                "entry_file": entry_file,
            },
            ensure_ascii=False,
        )

    if not entry_path.is_file():
        return json.dumps(
            {
                "ok": False,
                "error": "entry_file_not_a_file",
                "entry_file": entry_file,
            },
            ensure_ascii=False,
        )

    checked_css_paths, checked_js_paths, html_issues, missing_assets = _collect_review_paths(entry_path)
    css_issues = {format_display_path(path): _validate_css_file(path) for path in checked_css_paths}
    js_issues = {format_display_path(path): _validate_js_file(path) for path in checked_js_paths}

    flattened_issues: list[str] = []
    flattened_issues.extend(f"HTML: {issue}" for issue in html_issues)
    flattened_issues.extend(missing_assets)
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
            preview_info["url"] = f"http://{PREVIEW_HOST}:{port}/{preview_relative_path}"
            preview_info["port"] = port

    checked_files = [
        format_display_path(entry_path),
        *[format_display_path(path) for path in checked_css_paths],
        *[format_display_path(path) for path in checked_js_paths],
    ]

    warnings: list[str] = []
    if not checked_css_paths:
        warnings.append("No local CSS asset linked from the entry HTML file.")
    if not checked_js_paths:
        warnings.append("No local JS asset linked from the entry HTML file.")

    return json.dumps(
        {
            "ok": len(flattened_issues) == 0,
            "workspace_root": str(workspace_root),
            "working_directory": str(working_directory),
            "entry_file": format_display_path(entry_path),
            "checked_files": checked_files,
            "issues": flattened_issues,
            "warnings": warnings,
            "preview": preview_info,
            "summary": (
                "Frontend review passed with no obvious HTML/CSS/JS issues."
                if not flattened_issues
                else "Frontend review found issues. Fix them and rerun review_frontend_tool."
            ),
        },
        ensure_ascii=False,
    )
