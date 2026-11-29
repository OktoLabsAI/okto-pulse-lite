"""Record navigation documents and read-only fixture state before and after a browser run."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from lite_baseline_inventory import git
from replay_lite_stage_creation import OPENER, write


ROUTES = ("/", "/analytics", "/kg-health", "/cognitive-action-center")
APP = "frontend/src/App.tsx"
HANDLERS = {
    "popstate": ("    const handlePopstate = () => {", "    window.addEventListener('popstate',"),
    "entry": ("    const open = () => {\n      if (!canReadKGCognitive)", "    window.addEventListener('okto:open-cognitive-action-center',"),
    "exit": ("  const closeCognitiveActionCenter = () => {", "  useEscapeToClose(closeAnalytics,"),
}


def handler_fingerprints(commit):
    app = git("show", f"{commit}:{APP}").decode("utf-8").replace("\r\n", "\n")
    hashes = {}
    for name, (start_marker, end_marker) in HANDLERS.items():
        start = app.index(start_marker)
        end = app.index(end_marker, start)
        hashes[name] = sha256(app[start:end].strip().encode()).hexdigest()
    return hashes


def inspect_storage(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("BEGIN")
        integrity, = connection.execute("PRAGMA quick_check").fetchall()
        boards = [{"id": ident, "name": name}
                  for ident, name in connection.execute("SELECT id,name FROM boards ORDER BY name,id")]
        counts = {
            table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in ("boards", "stories", "specs", "cards")
        }
    if integrity != ("ok",):
        raise ValueError("Navigation fixture database failed quick_check")
    return {"boards": boards, "domain_counts": counts, "sqlite_quick_check": integrity[0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--phase", choices=("before", "after"), required=True)
    args = parser.parse_args()
    fixture = args.fixture.resolve()
    metadata = json.loads((fixture / ("ready.json" if args.phase == "before" else "server.json")).read_bytes())
    if metadata["original_stores_used"] is not False or urlsplit(metadata["url"]).hostname != "127.0.0.1":
        raise ValueError("Browser navigation requires the disposable loopback fixture")
    home = fixture / "home"
    database, = home.rglob("pulse.db")
    if not database.resolve().is_relative_to(home):
        raise ValueError("Navigation fixture resolved outside its disposable data directory")
    result = {"storage": inspect_storage(database)}
    if args.phase == "before":
        documents = {}
        for path in ROUTES:
            with OPENER.open(metadata["url"] + path, timeout=30) as response:
                documents[path] = {"status": response.status, "type": response.headers.get_content_type(),
                                   "sha256": sha256(response.read()).hexdigest()}
        result["documents"] = documents
    write(fixture / f"navigation-{args.phase}.json", result)


if __name__ == "__main__":
    main()
