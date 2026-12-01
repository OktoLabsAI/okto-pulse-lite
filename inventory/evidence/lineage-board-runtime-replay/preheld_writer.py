"""Hold the installed graph writer for the documented activation probes."""
from contextlib import contextmanager
from importlib import import_module


@contextmanager
def hold_writer(edition, home, board_id):
    native = edition == "baseline"
    core = "okto_pulse.core" if native else "core"
    app = "okto_pulse.community" if native else "pulse_lite"
    lock_type = import_module(f"{core}.kg.single_writer_lock").KGSingleWriterLock
    bound_port = import_module(f"{app}.adapters.coordination").build_root_bound_community_write_lock_port
    lock = lock_type(write_lock_port=bound_port(home))
    acquired = lock.acquire(board_id=board_id, operation="lineage_runtime_replay",
                            owner_id="isolated-lineage-replay", ttl_seconds=120)
    assert acquired.acquired and acquired.owner_token is not None
    released = False

    def release():
        nonlocal released
        if not released:
            assert lock.release(board_id=board_id, owner_token=acquired.owner_token)
            released = True

    try:
        yield release
    finally:
        release()



def attach(client, label, release, busy_count, outcome):
    """Release only after the specified number of real busy responses."""
    original = client.activate

    def controlled(observed_label, board_id):
        if observed_label != label:
            return original(observed_label, board_id)
        sender = client.call
        seen = 0

        def monitored(name, method, path, body=None):
            nonlocal seen
            result = sender(name, method, path, body)
            if seen < busy_count:
                assert result["status"] == 503, result
                seen += 1
                if seen == busy_count:
                    release()
            return result

        client.call = monitored
        try:
            attempts = original(observed_label, board_id)
            assert [item["status"] for item in attempts] == outcome, attempts
            return attempts
        finally:
            client.call = sender
            client.activate = original
    client.activate = controlled
