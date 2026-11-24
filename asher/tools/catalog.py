"""Build the default registry without importing hardware or model providers."""

from __future__ import annotations

import os
from pathlib import Path

from asher.config import AsherConfig
from asher.paths import application_catalog_path
from asher.memory.retrieval import MemoryRetriever
from asher.memory.store import MemoryStore
from asher.agent.routines import RoutineApprovalTool
from asher.security.audit import AuditLog
from asher.security.confirmations import ConfirmationStore
from asher.security.policy import PolicyEngine
from asher.storage import Database
from asher.tools.browser import BrowserTools
from asher.tools.computer import ComputerTools
from asher.tools.files import FileTools
from asher.tools.operator import OperatorTools
from asher.tools.memory import MemoryTools
from asher.tools.playwright_browser import PlaywrightConfig, PlaywrightTools
from asher.tools.registry import ToolRegistry
from asher.tools.system import SystemTools
from asher.tools.whatsapp import WhatsAppTools
from asher.tools.windows import AppCatalog, WindowsAppTools
from asher.tools.chrome import ChromeTools
from asher.tools.uia import UIATools, load_profiles


def build_registry(config: AsherConfig, database: Database | None = None, *, contact_resolver=None,
                   project_profiles=(), coding_adapters=None) -> ToolRegistry:
    database = database or Database(config.runtime.database)
    audit = AuditLog(config.runtime.audit_log)
    confirmations = ConfirmationStore(config.confirmation_seconds)
    registry = ToolRegistry(policy=PolicyEngine(), confirmations=confirmations, audit=audit)
    from asher.agent.project_supervisor import ProjectSupervisor
    adapters = dict(coding_adapters or {})
    if any(p.adapter == 'codex' for p in project_profiles) and 'codex' not in adapters:
        from asher.agent.codex_adapter import CodexAdapter
        adapters['codex'] = CodexAdapter(database)
    if any(p.adapter == 'antigravity' for p in project_profiles) and 'antigravity' not in adapters:
        from asher.agent.antigravity_adapter import AntigravityAdapter
        adapters['antigravity'] = AntigravityAdapter()
    registry.project_supervisor = ProjectSupervisor(database, project_profiles, adapters)
    for definition in registry.project_supervisor.definitions():
        registry.register(definition)

    catalog = AppCatalog(application_catalog_path(config.runtime.root))
    project_roots = [Path(__file__).resolve().parents[2]]
    project_roots.extend(profile.repo_root for profile in project_profiles)
    for definition in WindowsAppTools(catalog, project_roots=project_roots).definitions():
        registry.register(definition)
    for definition in ChromeTools().definitions():
        registry.register(definition)
    for definition in BrowserTools().definitions():
        registry.register(definition)
    for definition in SystemTools(config.runtime.screenshots).definitions():
        registry.register(definition)
    for definition in RoutineApprovalTool().definitions():
        registry.register(definition)

    roots = [config.runtime.root]
    configured_roots = os.getenv("ASHER_ALLOWED_ROOTS", "").strip()
    if configured_roots:
        roots.extend(Path(item.strip()) for item in configured_roots.split(os.pathsep) if item.strip())
    protected_runtime = [
        config.runtime.root/'project-profiles.json',
        config.runtime.database,
        Path(str(config.runtime.database) + "-wal"),
        Path(str(config.runtime.database) + "-shm"),
        config.runtime.audit_log,
    ]
    profile_path = os.getenv('ASHER_UIA_PROFILES', '').strip()
    resolved_profile = None
    configuration_error = False
    try:
        resolved_profile = Path(profile_path).resolve() if profile_path else None
        uia_profiles = load_profiles(profile_path)
    except (OSError, ValueError, TypeError):
        uia_profiles, configuration_error = (), True
    if resolved_profile is not None:
        protected_runtime.append(resolved_profile)
    for definition in UIATools(uia_profiles, configuration_error=configuration_error).definitions():
        registry.register(definition)
    files = FileTools(roots, protected_paths=protected_runtime)
    for definition in files.definitions():
        registry.register(definition)
    for definition in ComputerTools(roots).definitions():
        registry.register(definition)

    # Dedicated Playwright browser operator tools
    browser_domains = ("localhost", "127.0.0.1")
    configured_domains = os.getenv("ASHER_BROWSER_ALLOWED_DOMAINS", "").strip()
    if configured_domains:
        browser_domains = tuple(item.strip() for item in configured_domains.split(",") if item.strip())
    playwright_cfg = PlaywrightConfig(
        allowed_domains=browser_domains,
        allowed_roots=tuple(roots),
        protected_paths=tuple(protected_runtime),
        headless=os.getenv("ASHER_BROWSER_HEADLESS", "1").strip() not in {"0", "false", "False"},
        profiles_dir=config.runtime.root / "browser_profiles",
        downloads_dir=config.runtime.root / "downloads",
    )
    for definition in PlaywrightTools(playwright_cfg).definitions():
        registry.register(definition)

    memory_store = MemoryStore(database)
    for definition in MemoryTools(memory_store, MemoryRetriever(memory_store)).definitions():
        registry.register(definition)
    for definition in WhatsAppTools(contact_resolver=contact_resolver).definitions():
        registry.register(definition)
    # Keep existing provider schema ordering stable; explicit P15 requests are
    # routed to these typed tools by GoalDialogue before model planning.
    registry.operator_tools = OperatorTools(database, files, registry)
    for definition in registry.operator_tools.definitions():
        registry.register(definition)
    return registry
