from importlib import import_module
from inspect import Parameter, signature
import json
from pathlib import Path
import sys
from typing import get_args, get_type_hints

root, snapshots, result = (Path(value).resolve() for value in sys.argv[1:4])
edition = sys.argv[4]
tagged = edition == "baseline"
if tagged:
    core_source = snapshots / "okto-pulse-core/src"
    community_source = snapshots / "okto-pulse/src"
    sys.path[:0] = [str(core_source), str(community_source)]
    core, community = "okto_pulse.core", "okto_pulse.community"
else:
    core, community = "core", "pulse_lite"
    core_source = community_source = Path(sys.prefix).resolve()

origins = {}
def symbol(package, name, key):
    module = import_module(f"{package}.{name}")
    location = Path(module.__file__).resolve()
    assert location.is_relative_to(core_source if package == core else community_source), location
    origins[location.name] = location.as_posix()
    return getattr(module, key)

def params(method):
    return {item.name: {"kind": item.kind.name, "required": item.default is Parameter.empty,
                        "default": None if item.default is Parameter.empty else item.default}
            for item in signature(method).parameters.values()}

dictionaries = {}
for module, name in (("discovery_params_schema", "DiscoveryParamSchema"), ("mcp.filters", "SpecBoardFilters"),
                     ("ports.traceability", "TraceabilityReport"), ("domain.architecture_classification", "AuthoredIntegrationRequirement")):
    value = symbol(core, module, name)
    dictionaries[name] = {
        "annotations": {field: str(annotation) for field, annotation in get_type_hints(value, include_extras=True).items()},
        "required": sorted(value.__required_keys__), "optional": sorted(value.__optional_keys__),
        "total": value.__total__,
    }
marker = symbol(community, "adapters.global_discovery_bootstrap_marker", "BootstrapMarkerWrite")
states = symbol(core, "models.schemas", "OperationalCardStatus")
graph = symbol(core, "kg.interfaces.graph_query_execution", "GraphQueryExecution")
services = symbol(core, "ports.application_services", "ApplicationServiceCatalog")
implementation = symbol(core, "application.service_catalog", "CoreApplicationServiceCatalog")
director = {
    "graph_scope": params(graph.scope),
    "spec_resource_port": params(services.propagate_effective_resources_to_spec),
    "spec_resource_service": params(implementation.propagate_effective_resources_to_spec),
}
readback = {"edition": edition, "origins": origins, "typed_dicts": dictionaries,
            "named_tuple": {"fields": list(marker._fields), "example": marker("probe-only", True)._asdict()},
            "type_alias": {"operational_card_status": get_args(states)}, "signatures": director}
if not tagged:
    adapter = symbol(community, "adapters.grafx_query_execution", "CommunityGraphQueryExecution")
    execution = adapter()
    assert not execution.existing_only("inventory-test")
    with execution.scope("inventory-test", timeout_ms=30000, existing_only=True):
        assert execution.existing_only("inventory-test")
        with execution.scope("inventory-test", timeout_ms=30000):
            assert execution.existing_only("inventory-test")
    assert not execution.existing_only("inventory-test")
    readback["native_existing_only"] = True
    director["graph_adapter"] = params(adapter.scope)
    sys.path.insert(0, str(root / "scripts"))
    from verify_lite_wheel import verify_installed_wheel
    readback["wheel"] = verify_installed_wheel(Path(sys.argv[5]).resolve(), root, Path(sys.executable))
result.write_text(json.dumps(readback, indent=2) + "\n", encoding="utf-8")
print(edition, "typing runtime inspection passed")

