"""Packaged operational reference, shared by native MCP and pulse_read."""
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json


@lru_cache
def catalogue():
    root = files(__package__)
    manifest = json.loads(root.joinpath("manifest.json").read_bytes())
    resources = {}
    for item in manifest["resources"]:
        content = root.joinpath(item["path"]).read_bytes()
        if sha256(content).hexdigest() != item["sha256"]:
            raise ValueError(f"Packaged resource hash mismatch: {item['uri']}")
        resources[item["uri"]] = item | {"content": content.decode("utf-8")}
    return resources
