from email.message import Message
from io import BytesIO
import json
from pathlib import Path
import sys
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, "D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5/scripts")
from smoke_lite_wheel import activate_board_graph

origin = "http://127.0.0.1:1234"
board = "disposable-board"
body = {"board_id": board, "state": "ready"}
ready = lambda: BytesIO(json.dumps(body).encode())

def error(code=503, kind="board_runtime_busy", flagged=True, hint="1", payload=None):
    headers = Message()
    if hint is not None:
        headers["Retry-After"] = hint
    return HTTPError(origin, code, "fixture", headers, BytesIO(
        payload if payload is not None else json.dumps({"detail": {"code": kind, "retryable": flagged}}).encode(),
    ))

cases = {
    "direct": ([ready()], [], None),
    "acquire-and-observe-busy": ([error(), error(), ready()], [1, 2], None),
    "last-allowed-retry": ([error(), error(), error(), ready()], [1, 2, 4], None),
    "exhausted": ([error(), error(), error(), error()], [1, 2, 4], 503),
    "generic-unavailable": ([error(kind="board_runtime_unavailable")], [], 503),
    "busy-without-hint": ([error(hint=None)], [], 503),
    "busy-without-retryable": ([error(flagged=False)], [], 503),
    "malformed": ([error(payload=b"<html>failure</html>")], [], 503),
    "non-503": ([error(code=401)], [], 401),
}
results = {}
for name, (responses, expected_waits, expected_failure) in cases.items():
    client = Mock()
    client.open.side_effect = responses
    with patch("smoke_lite_wheel.time.sleep") as sleep:
        observed_failure = None
        try:
            activate_board_graph(client, origin, board)
        except HTTPError as caught:
            observed_failure = caught.code
    waits = [call.args[0] for call in sleep.call_args_list]
    assert waits == expected_waits and observed_failure == expected_failure
    assert client.open.call_count == len(responses)
    for call in client.open.call_args_list:
        assert call.args[0].get_method() == "POST" and call.args[0].full_url.endswith(f"/{board}/runtime/activate")
    results[name] = {"attempts": client.open.call_count, "delays": waits, "final_http_error": observed_failure}
Path("retry-contract.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(f"Passed {len(results)} smoke retry contract cases")