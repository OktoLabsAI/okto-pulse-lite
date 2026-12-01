"""Observe permission dispatch on the validation-cycle access adapter."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from sysconfig import get_path
from types import SimpleNamespace


class CallablePermissions:
    def __call__(self, permission):
        return permission == "spec.validation.read"


class NativeMethodWins(CallablePermissions):
    def has(self, permission):
        return False


class InvalidNativeMethod(CallablePermissions):
    has = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    source = args.source_root.resolve(strict=True) if args.source_root else None
    if source is not None:
        sys.path.insert(0, str(source / "src"))

    from core.domain.permissions import PermissionSet
    from pulse_lite.adapters import sqlalchemy_validation_cycle as adapter

    inputs = {
        "native_permissions": PermissionSet({"spec": {"validation": {"read": True, "submit": False}}}),
        "callable_permissions": CallablePermissions(),
        "unknown_permissions": SimpleNamespace(),
        "native_method_takes_precedence": NativeMethodWins(),
        "invalid_native_method": InvalidNativeMethod(),
    }
    decisions = {}
    for case, permissions in inputs.items():
        access = adapter._ValidationCycleAccess(permissions, ())
        decisions[case] = [access.has(name) for name in ("spec.validation.read", "spec.validation.submit")]
    module = Path(adapter.__file__).resolve(strict=True)
    if source is None and not module.is_relative_to(Path(get_path("purelib")).resolve()):
        raise ValueError(f"Expected installed validation adapter: {module}")
    result = {"module": (module.relative_to(source) if source else module).as_posix(),
              "module_sha256": hashlib.sha256(module.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "decisions": decisions}
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
