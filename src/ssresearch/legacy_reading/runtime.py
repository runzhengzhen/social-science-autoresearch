"""Explicit execution boundary for the optional migrated reading workflows."""
from __future__ import annotations

from contextvars import ContextVar
import importlib
import os
from pathlib import Path
import sys
import threading
from urllib.parse import urlsplit

from ..safety import ResearchError, private_directory

PROFILES = {
    "book": ("read_books", "openai", "file"),
    "literature": ("review_papers", "anthropic", "directory"),
    "ai-policy": ("analyze_ai_policy_papers", "deepseek", "directory"),
    "foreign-policy": ("analyze_foreign_policy_papers", "deepseek", "directory"),
    "science-knowledge": ("analyze_science_knowledge_papers", "deepseek", "directory"),
    "markdown-word": ("md_to_docx", None, "file"),
    "review-word": ("convert_review_to_docx", None, "file"),
}
_configuration = ContextVar("legacy_reading_configuration", default=None)
_run_lock = threading.Lock()


def _config():
    result = _configuration.get()
    if result is None:
        raise ResearchError("Use the legacy-read command with explicit input and output")
    return result


def legacy_input():
    return _config()["input"]


def legacy_output():
    return _config()["output"]


def legacy_model():
    return _config()["model"]


def legacy_api_key():
    config = _config()
    if not config["allow_network"]:
        raise ResearchError("Model calls require --allow-network")
    name = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "deepseek": "DEEPSEEK_API_KEY"}[config["provider"]]
    value = os.environ.get(name)
    if not value:
        raise ResearchError(f"Set {name} in the environment")
    return value


def legacy_base_url():
    return _config()["base_url"]


def run_legacy(profile: str, source: Path, output: Path, *, allow_network=False, model=None, base_url=None):
    if profile not in PROFILES:
        raise ResearchError("Unknown reading profile")
    module, provider, kind = PROFILES[profile]
    source, output = source.resolve(), output.resolve()
    if not source.exists() or (kind == "file" and not source.is_file()) or (kind == "directory" and not source.is_dir()):
        raise ResearchError(f"This profile requires an input {kind}")
    if output == source or output in source.parents or source in output.parents:
        raise ResearchError("Use an output directory outside the input tree")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ResearchError("Output must be a fresh empty directory; existing results are preserved")
    if provider and not allow_network:
        raise ResearchError("This profile sends document text to a model; specify --allow-network")
    if provider and (not isinstance(model, str) or not model.strip()):
        raise ResearchError("Select a currently supported model with --model")
    endpoint = base_url or {"openai":"https://api.openai.com/v1", "anthropic":"https://api.anthropic.com", "deepseek":"https://api.deepseek.com"}.get(provider)
    if endpoint:
        parsed = urlsplit(endpoint)
        if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname:
            raise ResearchError("Endpoint must not embed credentials, query parameters or fragments")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}):
            raise ResearchError("Use HTTPS or a loopback HTTP model endpoint")
    if not _run_lock.acquire(blocking=False):
        raise ResearchError("A migrated reading workflow is already running")
    token = _configuration.set({"input":source,"output":output,"allow_network":allow_network,
                                "model":model,"provider":provider,"base_url":endpoint})
    module_name = __package__ + "." + module
    try:
        if provider:
            legacy_api_key()  # Fail before creating output or importing optional dependencies.
        private_directory(output)
        sys.modules.pop(module_name, None)
        try:
            workflow = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            raise ResearchError("Install the legacy-reading extra for this workflow") from exc
        workflow.main()
        return {"profile":profile,"output":str(output),"status":"completed_needs_human_review",
                "network_enabled":bool(provider),"original_input_modified":False}
    finally:
        sys.modules.pop(module_name, None)
        _configuration.reset(token)
        _run_lock.release()
