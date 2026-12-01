import asyncio
import importlib
import json
import signal
import sys


async def receive_shutdown(install):
    received = []
    changed = asyncio.Event()

    def receive(signum):
        received.append(signum)
        changed.set()

    prior = signal.getsignal(signal.SIGINT)
    cleanup = install(receive)
    try:
        registered = signal.getsignal(signal.SIGINT)
        assert registered is not prior
        registered(int(signal.SIGINT), None)
        registered(int(signal.SIGINT), None)
        await asyncio.sleep(0)
        manual = list(received)
        for _ in range(2):
            changed.clear()
            signal.raise_signal(signal.SIGINT)
            await asyncio.wait_for(changed.wait(), timeout=5)
        assert received == [int(signal.SIGINT), int(signal.SIGINT)], received
    finally:
        for remove in cleanup:
            remove()
    return {"manual_invocation": manual, "os_signals": received,
            "prior_handler_restored": signal.getsignal(signal.SIGINT) is prior}


def prior_custom_handler(signum, frame):
    raise AssertionError("the application should own the signal while the check is running")


def run_probe(install, prior):
    original = signal.signal(signal.SIGINT, prior)
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(receive_shutdown(install))
    finally:
        loop.close()
        signal.signal(signal.SIGINT, original)


if __name__ == "__main__":
    main = importlib.import_module(sys.argv[1])
    install = main._install_shutdown_signal_handlers
    default = run_probe(install, signal.default_int_handler)
    custom = run_probe(install, prior_custom_handler)
    assert default == {"manual_invocation": [], "os_signals": [2, 2], "prior_handler_restored": True}
    assert custom["manual_invocation"] == [] and custom["os_signals"] == [2, 2]
    print(json.dumps({"module": sys.argv[1], "implementation_path": main.__file__,
                      "default_prior": default, "custom_prior": custom}, sort_keys=True))
