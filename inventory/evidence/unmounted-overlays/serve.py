"""Serve only the two temporary component builds over loopback."""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
from time import monotonic, sleep

work = Path(sys.argv[1])
listener = {}
for edition in ("baseline","lite"):
    directory = (work/edition/"frontend/dist").resolve(strict=True)
    assert directory.is_relative_to(work.resolve()) and (directory/"index.html").is_file()
    server = ThreadingHTTPServer(("127.0.0.1",0),
        functools.partial(SimpleHTTPRequestHandler,directory=str(directory)))
    Thread(target=server.serve_forever,daemon=True).start()
    listener[edition] = server
ready = {edition:"http://127.0.0.1:"+str(server.server_address[1]) for edition,server in listener.items()}
(work/"origins.json").write_text(json.dumps(ready,indent=2)+"\n",encoding="utf-8",newline="\n")
deadline = monotonic()+600
try:
    while not (work/"browser.done").is_file():
        assert monotonic()<deadline,"Browser captures did not finish"
        sleep(0.5)
finally:
    for server in listener.values():
        server.shutdown()
        server.server_close()
