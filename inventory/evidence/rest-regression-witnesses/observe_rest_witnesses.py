"""Observe installed HTTP responses in the pinned REST witness tests."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

import httpx
import pytest


class WitnessRecorder:
    def __init__(self, witnesses):
        requests = defaultdict(list)
        for operation, witness in witnesses.items():
            method, route = operation.split(":", 1)
            template = re.sub(r"\\\{[a-z_]+\\\}", "[^/]+", re.escape(route))
            requests[witness["case"]].append((operation, method, re.compile(template)))
        self.requests = requests
        self.active = None
        self.observations = defaultdict(Counter)

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_call(self, item):
        relative, separator, node = item.nodeid.partition("::")
        self.active = Path(relative).stem + separator + node
        try:
            yield
        finally:
            self.active = None

    def record(self, request, response):
        route = request.url.path
        if not route.startswith("/api/v1/"):
            route = "/api/v1" + route
        for operation, method, pattern in self.requests.get(self.active, ()):
            if request.method == method and pattern.fullmatch(route):
                self.observations[self.active][(operation, response.status_code)] += 1

    def report(self):
        return {node: [{"operation": op, "status": status, "requests": count}
                       for (op, status), count in sorted(rows.items())]
                for node, rows in sorted(self.observations.items())}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--group", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = json.loads(args.manifest.read_bytes())
    witnesses = {name: witness for name, witness in report["installed_witnesses"].items()
                 if witness["group"] == args.group}
    assert witnesses
    nodes = sorted({f"tests/{name}.py::{node}" for witness in witnesses.values()
                    for name, node in (witness["case"].split("::", 1),)})
    recorder = WitnessRecorder(witnesses)
    send_sync, send_async = httpx.Client.send, httpx.AsyncClient.send

    def capture_sync(self, request, *args, **kwargs):
        response = send_sync(self, request, *args, **kwargs)
        recorder.record(request, response)
        return response

    async def capture_async(self, request, *args, **kwargs):
        response = await send_async(self, request, *args, **kwargs)
        recorder.record(request, response)
        return response

    httpx.Client.send, httpx.AsyncClient.send = capture_sync, capture_async
    args.output.mkdir(parents=True)
    try:
        result = pytest.main(["-p", "no:cacheprovider", "-q", "--tb=short",
                              "--basetemp", str(args.output / "pytest"),
                              f"--junitxml={args.output / 'junit.xml'}", *nodes], plugins=[recorder])
    finally:
        httpx.Client.send, httpx.AsyncClient.send = send_sync, send_async
    output = {"group": args.group, "selectors": nodes, "exit": int(result), "cases": recorder.report()}
    (args.output / "observed.json").write_bytes((json.dumps(output, indent=2) + "\n").encode())
    for operation, witness in witnesses.items():
        observed = sorted(row["status"] for row in output["cases"].get(witness["case"], ())
                          if row["operation"] == operation)
        if observed != witness["statuses"]:
            print(f"{operation}: expected {witness['statuses']}, got {observed}")
            return 1
    return result


if __name__ == "__main__":
    raise SystemExit(main())
