"""Executable ownership contract for Core and Community distributions.

The audit joins four independent surfaces: source imports, project manifests,
lock package metadata, and built wheel metadata. A dependency is conformant only
when all available surfaces agree with the versioned ownership ledger below.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
import zipfile
from dataclasses import dataclass, field, replace
from email.message import Message
from email.parser import Parser
from pathlib import Path
from typing import Literal

from .repository_checkout import repository_package_path
from .wheel_metadata import read_distribution_metadata

CORE_DISTRIBUTION = "okto-pulse-core"
COMMUNITY_DISTRIBUTION = "okto-pulse"
LITE_DISTRIBUTION = "okto-pulse-lite"
LEDGER_VERSION = "F14.2"
LITE_LEDGER_VERSION = "F14.2-R5"
CORE_FORBIDDEN_DISTRIBUTION_IMPORT_PREFIXES: tuple[str, ...] = (
    "pulse_lite",
    "okto_pulse.community",
)

SourceOwner = Literal["core", "community"]
ImportMode = Literal["direct", "dynamic", "distribution"]


def normalize_distribution(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value.strip().lower())


@dataclass(frozen=True, slots=True)
class DistributionDependency:
    """One direct dependency and the source responsibility that requires it."""

    distribution: str
    declared_by: str
    source_owner: SourceOwner
    import_tokens: tuple[str, ...]
    import_mode: ImportMode
    source_paths: tuple[str, ...]
    required_extras: tuple[str, ...]
    rationale: str
    removal_criterion: str

    @property
    def normalized_distribution(self) -> str:
        return normalize_distribution(self.distribution)


@dataclass(frozen=True, slots=True)
class DependencyFinding:
    code: str
    owner: str
    surface: str
    dependency: str
    detail: str


@dataclass(frozen=True, slots=True)
class DistributionDependencyReport:
    ledger_version: str
    findings: tuple[DependencyFinding, ...]
    observed: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.findings

    def as_dict(self) -> dict[str, object]:
        return {
            "ledger_version": self.ledger_version,
            "ok": self.ok,
            "findings": [
                {
                    "code": finding.code,
                    "owner": finding.owner,
                    "surface": finding.surface,
                    "dependency": finding.dependency,
                    "detail": finding.detail,
                }
                for finding in self.findings
            ],
            "observed": self.observed,
        }


def _entry(
    distribution: str,
    declared_by: str,
    source_owner: SourceOwner,
    import_tokens: tuple[str, ...],
    import_mode: ImportMode,
    source_paths: tuple[str, ...],
    *,
    extras: tuple[str, ...] = (),
    rationale: str,
    removal_criterion: str,
) -> DistributionDependency:
    return DistributionDependency(
        distribution=distribution,
        declared_by=declared_by,
        source_owner=source_owner,
        import_tokens=import_tokens,
        import_mode=import_mode,
        source_paths=source_paths,
        required_extras=extras,
        rationale=rationale,
        removal_criterion=removal_criterion,
    )


def build_distribution_dependency_ledger() -> tuple[DistributionDependency, ...]:
    """Return the versioned F14 direct-dependency ownership ledger."""

    core = CORE_DISTRIBUTION
    community = COMMUNITY_DISTRIBUTION
    return (
        _entry(
            "pydantic", core, "core", ("pydantic",), "direct",
            ("src/core/application/use_cases/import_export.py",),
            rationale="Domain DTOs and application commands use Pydantic contracts.",
            removal_criterion="Replace all public validation models with stdlib contracts.",
        ),
        _entry(
            "pydantic-core",
            core,
            "core",
            ("pydantic_core",),
            "direct",
            ("src/core/mcp/server.py",),
            rationale=(
                "The MCP argument boundary emits JSON-safe custom validation "
                "errors without embedding exception objects in error context."
            ),
            removal_criterion=(
                "Pydantic exposes an equivalent public custom-error contract, "
                "or the MCP host no longer requires the raw-envelope validator."
            ),
        ),
        _entry(
            "typing-extensions",
            core,
            "core",
            ("typing_extensions",),
            "direct",
            (
                "src/core/discovery_params_schema.py",
                "src/core/mcp/helpers.py",
                "src/core/mcp/filters.py",
            ),
            rationale=(
                "Python 3.11 requires the backported TypedDict implementation "
                "for Pydantic-compatible runtime schema materialization."
            ),
            removal_criterion=(
                "Raise the minimum supported Python version to one whose stdlib "
                "TypedDict satisfies every supported Pydantic runtime."
            ),
        ),
        _entry(
            "PyYAML", core, "core", ("yaml",), "direct",
            ("src/core/application/processors/deterministic_kg.py",),
            rationale="The deterministic processor reads the packaged taxonomy resource.",
            removal_criterion="Compile the taxonomy into a stdlib-readable packaged format.",
        ),
        _entry(
            "orjson", core, "core", ("orjson",), "direct",
            ("src/core/services/delivery_summary.py",
             "src/core/services/persisted_delivery_readiness.py"),
            rationale="Core fingerprints authorized delivery populations and persisted-readiness manifests with deterministic sorted JSON.",
            removal_criterion="Replace population serialization while preserving the versioned digest and cursor binding contract.",
        ),
        _entry(
            "orjson", community, "community", ("orjson",), "direct",
            ("src/pulse_lite/adapters/sqlalchemy_persisted_readiness.py",),
            rationale="The persisted readiness adapter encodes bounded snapshot rows and restores their exact serialized facts.",
            removal_criterion="Replace snapshot serialization with an equivalent measured implementation and preserve exact generation manifests.",
        ),
        _entry(
            "pydantic-core", community, "community", ("pydantic_core",), "direct",
            ("src/pulse_lite/adapters/mcp_host.py",),
            rationale="The MCP host classifies Pydantic validation error codes using the canonical ErrorType contract.",
            removal_criterion="Pydantic exposes ErrorType through its public package or the host no longer classifies validation codes.",
        ),
        _entry(
            CORE_DISTRIBUTION, community, "community", ("okto_pulse",), "distribution",
            ("src/pulse_lite/adapters/composition.py",),
            rationale="Community composes public Core ports and application services.",
            removal_criterion="Never while Community remains an edition of this Core.",
        ),
        _entry(
            "fastapi", community, "community", ("fastapi",), "direct",
            ("src/pulse_lite/api/agents.py",),
            rationale="Community owns the local HTTP inbound adapter and application host.",
            removal_criterion="Replace the Community HTTP adapter implementation.",
        ),
        _entry(
            "starlette", community, "community", ("starlette",), "direct",
            ("src/pulse_lite/adapters/mcp_host.py",),
            rationale="Community ASGI middleware and response adapters import Starlette.",
            removal_criterion="Remove direct Starlette usage from Community source.",
        ),
        _entry(
            "pydantic", community, "community", ("pydantic",), "direct",
            ("src/pulse_lite/api/allowed_transitions.py",),
            rationale="HTTP request and response schemas are Community transport models.",
            removal_criterion="Generate transport schemas without direct Pydantic usage.",
        ),
        _entry(
            "pydantic-settings", community, "community", ("pydantic_settings",), "direct",
            ("src/pulse_lite/config.py",),
            rationale="Community owns environment and .env parsing for local operation.",
            removal_criterion="Replace the Community environment settings loader.",
        ),
        _entry(
            "python-multipart", community, "community", ("multipart",), "dynamic",
            ("src/pulse_lite/api/attachments.py",),
            rationale="FastAPI loads multipart support for the attachment upload route.",
            removal_criterion="Remove multipart upload handling from the Community host.",
        ),
        _entry(
            "sqlalchemy", community, "community", ("sqlalchemy",), "direct",
            ("src/pulse_lite/adapters/coordination.py",), extras=("asyncio",),
            rationale="Community owns the local relational UoW and repository adapters.",
            removal_criterion="Replace all Community relational adapters with another stack.",
        ),
        _entry(
            "aiosqlite", community, "community", ("aiosqlite",), "dynamic",
            ("src/pulse_lite/config.py",),
            rationale="SQLAlchemy resolves the local sqlite+aiosqlite driver by URL.",
            removal_criterion="Stop supporting the local SQLite relational adapter.",
        ),
        _entry(
            "anyio", community, "community", ("anyio",), "direct",
            ("src/pulse_lite/adapters/storage.py",),
            rationale="The local storage adapter executes blocking filesystem work safely.",
            removal_criterion="Remove direct AnyIO use from Community adapters.",
        ),
        _entry(
            "filelock", community, "community", ("filelock",), "direct",
            (
                "src/pulse_lite/adapters/rebuild_audit_storage.py",
            ),
            rationale=(
                "Community owns cross-process locking for durable rebuild audit "
                "artifacts."
            ),
            removal_criterion=(
                "Replace the Community filesystem rebuild artifact store or its "
                "interprocess locking implementation."
            ),
        ),
        _entry(
            "httpx", community, "community", ("httpx",), "direct",
            ("src/pulse_lite/adapters/content_ingestion.py",),
            rationale="The local content ingestion adapter performs outbound HTTP reads.",
            removal_criterion="Replace or remove the Community ingestion HTTP adapter.",
        ),
        _entry(
            "fastmcp", community, "community", ("fastmcp",), "direct",
            ("src/pulse_lite/adapters/mcp_host.py",),
            rationale="Community owns the concrete MCP runtime host.",
            removal_criterion="Replace the Community MCP runtime implementation.",
        ),
        _entry(
            "authlib", community, "community", ("authlib",), "dynamic",
            ("src/pulse_lite/adapters/mcp_host.py",),
            rationale=(
                "FastMCP 2.x imports Authlib's JWT compatibility namespace; "
                "Community pins the supported 1.6 line until the host migrates "
                "to FastMCP 3 and joserfc."
            ),
            removal_criterion=(
                "Remove the compatibility pin after the concrete Community MCP "
                "host no longer loads authlib.jose."
            ),
        ),
        _entry(
            "mcp", community, "community", ("mcp",), "direct",
            ("src/pulse_lite/adapters/mcp_host.py",),
            rationale="Community owns the concrete MCP protocol response adapter.",
            removal_criterion="Remove direct MCP protocol-type usage from Community source.",
        ),
        _entry(
            "uvicorn", community, "community", ("uvicorn",), "direct",
            ("src/pulse_lite/main.py",), extras=("standard",),
            rationale="The Community CLI owns the local ASGI server process.",
            removal_criterion="Replace Uvicorn as the local Community server.",
        ),
        _entry(
            "wsproto", community, "community", ("wsproto",), "dynamic",
            ("src/pulse_lite/main.py",),
            rationale="The Uvicorn host selects wsproto explicitly at runtime.",
            removal_criterion="Stop selecting the wsproto WebSocket backend.",
        ),
        _entry(
            "apscheduler", community, "community", ("apscheduler",), "direct",
            ("src/pulse_lite/adapters/scheduler.py",),
            rationale="Community owns scheduled local worker execution.",
            removal_criterion="Replace the Community scheduler adapter.",
        ),
        _entry(
            "okto-grafx", community, "community", ("okto_grafx",), "direct",
            ("src/pulse_lite/adapters/grafx_graph_store.py",),
            extras=("accel",),
            rationale="Community owns the embedded local-first graph implementation.",
            removal_criterion="Replace the embedded graph adapter.",
        ),
        _entry(
            "requests", community, "community", ("requests",), "direct",
            ("src/pulse_lite/adapters/telemetry_sender.py",),
            rationale="The opt-in Community telemetry sender owns its HTTP transport.",
            removal_criterion="Replace the requests-based telemetry transport.",
        ),
        _entry(
            "chardet", community, "community", ("chardet",), "dynamic",
            ("src/pulse_lite/main.py",),
            rationale="The Community requests transport pins its charset companion explicitly.",
            removal_criterion="Remove the requests telemetry transport compatibility pin.",
        ),
        _entry(
            "sentence-transformers", community, "community",
            ("sentence_transformers",), "direct",
            ("src/pulse_lite/adapters/embedding.py",),
            rationale="Community owns concrete local embedding and reranking providers.",
            removal_criterion="Replace the local sentence-transformers adapters.",
        ),
    )


def build_lite_distribution_dependency_ledger() -> tuple[DistributionDependency, ...]:
    """Keep both source owners under the single R5 declaring distribution."""
    return (
        *(
            replace(entry, declared_by=LITE_DISTRIBUTION)
            for entry in build_distribution_dependency_ledger()
            if entry.normalized_distribution != CORE_DISTRIBUTION
        ),
        _entry(
            "anyio", LITE_DISTRIBUTION, "core", ("anyio",), "direct",
            ("src/core/application/use_cases/architecture_crud.py", "src/core/services/architecture.py"),
            rationale="Architecture authoring validates Mermaid source off the application event loop.",
            removal_criterion="Preserve off-loop validation using a replacement thread executor.",
        ),
        _entry(
            "mini-racer", LITE_DISTRIBUTION, "core", ("py_mini_racer",), "direct",
            ("src/core/services/architecture_mermaid.py",),
            rationale="The local Mermaid parser runs in an isolated JavaScript context.",
            removal_criterion="Replace Mermaid validation with equivalent syntax, execution and resource bounds.",
        ),
        _entry(
            "jsonschema", LITE_DISTRIBUTION, "community", ("jsonschema",), "direct",
            ("src/pulse_lite/adapters/lite_mcp_host.py",),
            rationale="The Lite host validates output schemas before publishing a tool result.",
            removal_criterion="Replace the host's JSON Schema validation with equivalent contract enforcement.",
        ),
    )


def is_lite_distribution_checkout(repo: Path) -> bool:
    return is_lite_distribution_manifest(repo / "pyproject.toml")


def is_lite_distribution_manifest(manifest: Path) -> bool:
    if not manifest.is_file():
        return False
    project = tomllib.loads(manifest.read_text(encoding="utf-8")).get("project", {})
    return normalize_distribution(project.get("name", "")) == LITE_DISTRIBUTION


def _parse_requirement(spec: str) -> tuple[str, tuple[str, ...]]:
    match = re.match(r"\s*([A-Za-z0-9_.-]+)(?:\[([^]]+)\])?", spec)
    if match is None:
        return "", ()
    extras = tuple(sorted(part.strip().lower() for part in (match.group(2) or "").split(",") if part.strip()))
    return normalize_distribution(match.group(1)), extras


def _manifest_dependencies(path: Path) -> dict[str, tuple[str, ...]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    rows: dict[str, tuple[str, ...]] = {}
    for requirement in data.get("project", {}).get("dependencies", ()) or ():
        name, extras = _parse_requirement(requirement)
        if name:
            rows[name] = extras
    return rows


def _lock_dependencies(path: Path, package_name: str) -> dict[str, tuple[str, ...]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    package = next(
        (row for row in data.get("package", ()) if row.get("name") == package_name),
        None,
    )
    if package is None:
        return {}
    # uv omits empty compatibility extras from resolved dependency edges, but
    # preserves the requested extra in this package's requires-dist metadata.
    requested_extras: dict[str, tuple[str, ...]] = {}
    for requirement in package.get("metadata", {}).get("requires-dist", ()):
        if re.search(r"\bextra\s*==", requirement.get("marker", "")):
            continue
        requested_extras[normalize_distribution(requirement["name"])] = tuple(
            sorted(requirement.get("extras", ()) or ())
        )
    rows: dict[str, tuple[str, ...]] = {}
    for dependency in package.get("dependencies", ()) or ():
        extras = dependency.get("extra", dependency.get("extras", ())) or ()
        name = normalize_distribution(dependency["name"])
        rows[name] = tuple(sorted(extras)) or requested_extras.get(name, ())
    return rows


def _wheel_dependencies(
    path: Path, *, metadata: Message | None = None
) -> dict[str, tuple[str, ...]]:
    if metadata is None:
        text, source = read_distribution_metadata(path)
        if text is None:
            raise ValueError(f"Wheel metadata unavailable: {source}")
        metadata = Parser().parsestr(text)
    rows: dict[str, tuple[str, ...]] = {}
    for requirement in metadata.get_all("Requires-Dist", []):
        # Optional dependency groups are serialized into wheel metadata with an
        # ``extra == ...`` marker.  They are install-time development/features
        # surfaces, not unconditional runtime dependencies of the distribution.
        if re.search(r"(?:^|;)\s*extra\s*==", requirement, flags=re.IGNORECASE):
            continue
        name, extras = _parse_requirement(requirement)
        if name:
            rows[name] = extras
    return rows


def _ast_import_tokens(
    tree: ast.AST,
    *,
    forbidden_prefixes: tuple[str, ...] = (),
    internal_roots: tuple[str, ...] = ("okto_pulse",),
) -> tuple[tuple[str, int], ...]:
    observed: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.append(node.module)
            modules.extend(
                prefix
                for prefix in forbidden_prefixes
                for parent, separator, child in (prefix.rpartition("."),)
                if separator
                and node.module == parent
                and any(alias.name == child for alias in node.names)
            )
        for module in modules:
            forbidden_prefix = next(
                (
                    prefix
                    for prefix in forbidden_prefixes
                    if module == prefix or module.startswith(prefix + ".")
                ),
                None,
            )
            token = forbidden_prefix or module.split(".")[0]
            if forbidden_prefix is None and (token in sys.stdlib_module_names or token in internal_roots):
                continue
            observed.append((token, node.lineno))
    return tuple(observed)


def _wheel_imports(
    path: Path,
    *,
    package_prefix: str,
    forbidden_prefixes: tuple[str, ...] = (),
    internal_roots: tuple[str, ...] = ("okto_pulse",),
) -> dict[str, tuple[str, ...]]:
    """AST-scan packaged Python, independent of the source checkout."""

    observed: dict[str, list[str]] = {}
    with zipfile.ZipFile(path) as archive:
        for member in sorted(archive.namelist()):
            normalized = member.replace("\\", "/")
            if not (
                normalized.startswith(package_prefix.rstrip("/") + "/")
                and normalized.endswith(".py")
            ):
                continue
            source = archive.read(member).decode("utf-8")
            tree = ast.parse(source, filename=normalized)
            for token, line in _ast_import_tokens(
                tree,
                forbidden_prefixes=forbidden_prefixes,
                internal_roots=internal_roots,
            ):
                observed.setdefault(token, []).append(f"{normalized}:{line}")
    return {token: tuple(rows) for token, rows in sorted(observed.items())}


def _wheel_forbidden_package_paths(
    path: Path,
    *,
    forbidden_prefixes: tuple[str, ...],
) -> tuple[str, ...]:
    with zipfile.ZipFile(path) as archive:
        return tuple(
            sorted(
                member
                for member in archive.namelist()
                if any(
                    member.replace("\\", "/") == prefix.rstrip("/")
                    or member.replace("\\", "/").startswith(
                        prefix.rstrip("/") + "/"
                    )
                    for prefix in forbidden_prefixes
                )
            )
        )


def _source_imports(
    root: Path,
    *,
    forbidden_prefixes: tuple[str, ...] = (),
    internal_roots: tuple[str, ...] = ("okto_pulse",),
) -> dict[str, tuple[str, ...]]:
    observed: dict[str, list[str]] = {}
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for token, line in _ast_import_tokens(
            tree,
            forbidden_prefixes=forbidden_prefixes,
            internal_roots=internal_roots,
        ):
            observed.setdefault(token, []).append(f"{path.as_posix()}:{line}")
    return {token: tuple(locations) for token, locations in sorted(observed.items())}


def _compare_surface(
    *,
    owner: str,
    surface: str,
    expected: dict[str, tuple[str, ...]],
    actual: dict[str, tuple[str, ...]],
    findings: list[DependencyFinding],
) -> None:
    for dependency in sorted(expected.keys() - actual.keys()):
        findings.append(DependencyFinding("dependency_missing", owner, surface, dependency, "Expected direct dependency is absent."))
    for dependency in sorted(actual.keys() - expected.keys()):
        findings.append(DependencyFinding("dependency_unowned", owner, surface, dependency, "Direct dependency has no ownership-ledger entry."))
    for dependency in sorted(expected.keys() & actual.keys()):
        if expected[dependency] != actual[dependency]:
            findings.append(
                DependencyFinding(
                    "dependency_extra_drift",
                    owner,
                    surface,
                    dependency,
                    f"Expected extras {expected[dependency]!r}; observed {actual[dependency]!r}.",
                )
            )


def _audit_import_ownership(
    *,
    owner: SourceOwner,
    surface: str,
    imports: dict[str, tuple[str, ...]],
    entries: tuple[DistributionDependency, ...],
    manifests: dict[str, dict[str, tuple[str, ...]]],
    findings: list[DependencyFinding],
) -> None:
    import_index = {
        token: entry
        for entry in entries
        if entry.source_owner == owner and entry.import_mode == "direct"
        for token in entry.import_tokens
    }
    for token, locations in imports.items():
        if owner == "core" and token in CORE_FORBIDDEN_DISTRIBUTION_IMPORT_PREFIXES:
            findings.append(DependencyFinding("forbidden_distribution_edge", owner, surface, token, locations[0]))
            continue
        entry = import_index.get(token)
        if entry is None:
            findings.append(DependencyFinding("source_import_unowned", owner, surface, token, locations[0]))
            continue
        if entry.normalized_distribution not in manifests.get(entry.declared_by, {}):
            findings.append(DependencyFinding("hidden_transitive_dependency", owner, surface, token, locations[0]))
    for token, entry in import_index.items():
        if token not in imports:
            findings.append(DependencyFinding("ledger_direct_import_stale", owner, surface, entry.distribution, token))


def audit_distribution_dependencies(
    *,
    core_repo: Path,
    community_repo: Path,
    core_wheel: Path | None = None,
    community_wheel: Path | None = None,
    lite_wheel: Path | None = None,
    ledger: tuple[DistributionDependency, ...] | None = None,
) -> DistributionDependencyReport:
    """Audit ownership and parity across source, manifest, lock, and wheels."""

    lite = core_repo.resolve() == community_repo.resolve() and is_lite_distribution_checkout(core_repo)
    if lite and (core_wheel is not None or community_wheel is not None):
        raise ValueError("Use lite_wheel for the Pulse Lite distribution audit")
    if not lite and lite_wheel is not None:
        raise ValueError("lite_wheel requires the Pulse Lite monorepo")
    entries = ledger or (
        build_lite_distribution_dependency_ledger() if lite else build_distribution_dependency_ledger()
    )
    findings: list[DependencyFinding] = []
    repos = (
        {LITE_DISTRIBUTION: core_repo}
        if lite else {CORE_DISTRIBUTION: core_repo, COMMUNITY_DISTRIBUTION: community_repo}
    )
    owners: dict[SourceOwner, Path] = {
        "core": repository_package_path(core_repo, "core"),
        "community": repository_package_path(community_repo, "community"),
    }
    package_roots = {"core": owners["core"], "pulse_lite": owners["community"]}
    wheels = {LITE_DISTRIBUTION: lite_wheel} if lite else {
        CORE_DISTRIBUTION: core_wheel, COMMUNITY_DISTRIBUTION: community_wheel,
    }
    observed: dict[str, dict[str, tuple[str, ...]]] = {}
    manifests = {name: _manifest_dependencies(repo / "pyproject.toml") for name, repo in repos.items()}
    internal_roots = ("okto_pulse", "core", "pulse_lite")

    ledger_keys: set[tuple[str, ...]] = set()
    for entry in entries:
        key = (entry.declared_by, entry.normalized_distribution)
        if lite:
            key += (entry.source_owner,)
        if key in ledger_keys:
            findings.append(DependencyFinding("ledger_duplicate", entry.declared_by, "ledger", entry.distribution, "Duplicate distribution ownership row."))
        ledger_keys.add(key)
        if not entry.rationale.strip() or not entry.removal_criterion.strip() or not entry.source_paths:
            findings.append(DependencyFinding("ledger_incomplete", entry.declared_by, "ledger", entry.distribution, "Rationale, source paths, and removal criterion are mandatory."))
        repo = repos.get(entry.declared_by)
        if repo is None:
            findings.append(DependencyFinding("ledger_owner_unknown", entry.declared_by, "ledger", entry.distribution, "Unknown declaring distribution."))
            continue
        for source_path in entry.source_paths:
            path = Path(source_path)
            if len(path.parts) >= 2 and path.parts[0] == "src" and path.parts[1] in package_roots:
                path = package_roots[path.parts[1]].joinpath(*path.parts[2:])
            else:
                path = repo / path
            if not path.exists():
                findings.append(DependencyFinding("ledger_source_missing", entry.declared_by, "ledger", entry.distribution, source_path))

    for distribution, repo in repos.items():
        expected: dict[str, tuple[str, ...]] = {}
        for entry in entries:
            if entry.declared_by != distribution:
                continue
            name = entry.normalized_distribution
            extras = tuple(sorted(entry.required_extras))
            if name in expected and expected[name] != extras:
                findings.append(DependencyFinding("ledger_conflicting_extras", distribution, "ledger", name, "Logical owners disagree on the direct dependency extras."))
            expected[name] = extras
        manifest = manifests[distribution]
        lock = _lock_dependencies(repo / "uv.lock", distribution)
        observed[distribution] = {
            "expected": tuple(sorted(expected)),
            "manifest": tuple(sorted(manifest)),
            "lock": tuple(sorted(lock)),
        }
        _compare_surface(owner=distribution, surface="manifest", expected=expected, actual=manifest, findings=findings)
        _compare_surface(owner=distribution, surface="lock", expected=expected, actual=lock, findings=findings)
        wheel = wheels[distribution]
        if wheel is not None:
            if not wheel.exists():
                findings.append(DependencyFinding("wheel_missing", distribution, "wheel", distribution, wheel.as_posix()))
                continue
            text, metadata_source = read_distribution_metadata(wheel)
            if text is None:
                findings.append(DependencyFinding(
                    "wheel_metadata_unavailable", distribution, "wheel", "wheel_metadata", metadata_source,
                ))
            else:
                metadata = Parser().parsestr(text)
                is_archive = metadata_source.startswith("wheel:")
                wheel_dependencies = _wheel_dependencies(wheel, metadata=metadata)
                observed[distribution]["wheel"] = tuple(sorted(wheel_dependencies))
                _compare_surface(owner=distribution, surface="wheel", expected=expected, actual=wheel_dependencies, findings=findings)
                if distribution == CORE_DISTRIBUTION and is_archive:
                    forbidden_paths = _wheel_forbidden_package_paths(
                        wheel,
                        forbidden_prefixes=("okto_pulse/community",),
                    )
                    observed[distribution]["wheel_forbidden_paths"] = forbidden_paths
                    for forbidden_path in forbidden_paths:
                        findings.append(
                            DependencyFinding(
                                "forbidden_wheel_package_path",
                                distribution,
                                "wheel",
                                "pulse_lite",
                                forbidden_path,
                            )
                        )
                    wheel_imports = _wheel_imports(
                        wheel,
                        package_prefix="okto_pulse/core",
                        forbidden_prefixes=(
                            CORE_FORBIDDEN_DISTRIBUTION_IMPORT_PREFIXES
                        ),
                    )
                    observed[distribution]["wheel_imports"] = tuple(
                        sorted(wheel_imports)
                    )
                    for prefix in CORE_FORBIDDEN_DISTRIBUTION_IMPORT_PREFIXES:
                        for location in wheel_imports.get(prefix, ()):
                            findings.append(
                                DependencyFinding(
                                    "forbidden_distribution_edge",
                                    distribution,
                                    "wheel",
                                    prefix,
                                    location,
                                )
                            )
                if lite:
                    project = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
                    identity = (normalize_distribution(metadata.get("Name", "")), metadata["Version"])
                    if identity != (distribution, project["version"]):
                        findings.append(DependencyFinding("wheel_identity_mismatch", distribution, "wheel", distribution, "Wheel must identify the Lite project at its declared version."))
                if lite and is_archive:
                    with zipfile.ZipFile(wheel) as archive:
                        members = set(archive.namelist())
                    for owner, package in (("core", "core"), ("community", "pulse_lite")):
                        if f"{package}/__init__.py" not in members:
                            findings.append(DependencyFinding("wheel_package_missing", owner, "wheel", package, "Expected package is absent."))
                        imports = _wheel_imports(
                            wheel,
                            package_prefix=package,
                            forbidden_prefixes=CORE_FORBIDDEN_DISTRIBUTION_IMPORT_PREFIXES if owner == "core" else (),
                            internal_roots=internal_roots,
                        )
                        observed.setdefault(owner, {})["wheel_imports"] = tuple(sorted(imports))
                        _audit_import_ownership(
                            owner=owner, surface="wheel", imports=imports,
                            entries=entries, manifests=manifests, findings=findings,
                        )

    for owner, source_root in owners.items():
        if lite and not (source_root / "__init__.py").is_file():
            findings.append(DependencyFinding("source_package_missing", owner, "source", source_root.name, "Expected package is absent."))
        imports = _source_imports(
            source_root,
            forbidden_prefixes=(
                CORE_FORBIDDEN_DISTRIBUTION_IMPORT_PREFIXES
                if owner == "core"
                else ()
            ),
            internal_roots=internal_roots,
        )
        observed.setdefault(owner, {})["source_imports"] = tuple(sorted(imports))
        _audit_import_ownership(
            owner=owner, surface="source", imports=imports,
            entries=entries, manifests=manifests, findings=findings,
        )

    return DistributionDependencyReport(
        ledger_version=LITE_LEDGER_VERSION if lite else LEDGER_VERSION,
        findings=tuple(findings),
        observed=observed,
    )


__all__ = [
    "COMMUNITY_DISTRIBUTION",
    "CORE_DISTRIBUTION",
    "LEDGER_VERSION",
    "LITE_DISTRIBUTION",
    "DependencyFinding",
    "DistributionDependency",
    "DistributionDependencyReport",
    "audit_distribution_dependencies",
    "build_distribution_dependency_ledger",
    "build_lite_distribution_dependency_ledger",
    "is_lite_distribution_checkout",
    "is_lite_distribution_manifest",
    "normalize_distribution",
]
