"""Run the historical R6.4 journey against a disposable installed Lite home."""

from argparse import ArgumentParser
from contextlib import closing
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener
from zipfile import ZipFile

from lite_relocate_sources import transform
from verify_lite_board_settings_runtime import serve
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import read_json
from verify_lite_test_declarations import digest, git
from verify_lite_wheel import verify_installed_wheel


ROOT = Path(__file__).resolve().parents[1]


def load_journey():
    path = ROOT / "tests/installed_acceptance_v043.py"
    baseline = git(ROOT, "show", "refs/tags/upstream/community/v0.4.3:tests/installed_acceptance_v043.py")
    require(path.read_text(encoding="utf-8").encode() == transform(baseline.encode()),
            "The historical journey differs beyond the recorded package namespace relocation")
    source = spec_from_file_location("historical_r6_journey", path)
    require(source is not None and source.loader is not None, "The historical journey cannot be loaded")
    helper = module_from_spec(source)
    source.loader.exec_module(helper)
    return helper


def historical_config(helper, path: Path, evidence: dict) -> dict:
    config = read_json(path)
    journal = read_json(verify_file(ROOT, evidence["historical_result"]))
    require(journal["config_sha256"] == helper.digest(helper.canonical(config)) and journal["state"] == "completed",
            "The fixture configuration differs from the archived observed run")
    repository = Path(config["provenance"]["repository"]).resolve(strict=True)
    for label, base in config["bases"].items():
        recorded = evidence["fixture_targets"][label]
        actual = helper.digest(helper.git_bytes(repository, "show", f"{base['revision']}:{helper.TARGET_PATH}"))
        require((base["revision"], base["source_sha256"]) == (recorded["commit"], recorded["sha256"])
                and actual == recorded["sha256"], f"Historical Git Target differs for {label}")
    return config


def prepare_home(python: Path, work: Path, source: Path) -> None:
    for key in ("DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "PYTHONHOME", "PYTHONPATH"):
        os.environ.pop(key, None)
    os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", KG_EMBEDDING_MODE="stub", HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", OKTO_PULSE_TERMS_ACCEPTED="1", OKTO_PULSE_NO_BANNER="1")
    home = work / "lite-home"
    with (work / "init.log").open("xb") as log:
        subprocess.run([str(python), "-I", "-B", "-m", "pulse_lite.cli", "init", "--home", str(home)],
                       cwd=work, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
    target = (home / "data/pulse.db").resolve(strict=True)
    require(target.is_relative_to(work), "The test store must be inside the disposable home")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as archive:
        with closing(sqlite3.connect(target)) as copy:
            archive.backup(copy)


def live_frontend_verifier(helper, wheel: Path, log: Path, installed: dict, targets: dict):
    prefix = "pulse_lite/frontend_dist/"
    with ZipFile(wheel) as package:
        manifest = json.loads(package.read(prefix + "pulse-frontend-contract.json"))
        files = {row["path"]: package.read(prefix + row["path"]) for row in manifest["files"]}
        require(all(helper.digest(files[row["path"]]) == row["sha256"] for row in manifest["files"]),
                "The wheel frontend manifest differs from its assets")
    expected_html = files.pop("index.html").decode().replace("\r\n", "\n").replace(
        "</head>", '  <script src="/config.js"></script>\n</head>')
    require(all(path.startswith("assets/") for path in files), "Unexpected packaged frontend routes")
    module_scripts = re.findall(r'<script[^>]+type="module"[^>]+src="([^"]+)"', expected_html)
    require(module_scripts and all(path.removeprefix("/") in files for path in module_scripts),
            "The HTML entry point does not reference packaged scripts")
    startup = log.read_text(encoding="utf-8")
    processes = set(re.findall(r"Started server process \[(\d+)\]", startup))
    require(len(processes) == 1, "The Lite listeners do not share one installed process")
    runtime = {"pid": int(next(iter(processes))), "wheel_sha256": installed["wheel_sha256"]}

    def verify(config, rest, journal):
        require(rest.base == config["base_url"] and f" on {rest.base} (" in startup,
                "The browser and REST entry point differ from the Lite listener")
        served = {}
        for path, packaged in sorted(files.items()):
            content = rest.request("installed-asset", "/" + path, binary=True)
            require(content == packaged, f"Installed frontend differs at {path}")
            served["/" + path] = helper.digest(content)
        index = rest.request("installed-index", "/", binary=True).decode()
        require(index == expected_html, "The served Lite index differs from the wheel and native runtime injection")
        proof = {"observed_at": helper.now(), "runtime": runtime, "installed_members_verified": installed["installed_member_count"],
                 "historical_git_targets": targets, "frontend_file_count": len(served) + 1,
                 "module_scripts": module_scripts, "served_assets": served}
        journal.save(journal.stem("installed-lite-provenance") + ".json", proof)
        return proof

    return verify


def prepare_native_state(helper, journey, api) -> None:
    journey.proofs()
    card_id = journey.c["human"]["card_id"]
    before = api("GET", f"/cards/{card_id}")
    require((before["id"], before["board_id"], before["spec_id"], before["status"]) ==
            (card_id, helper.BOARD, helper.SPEC, "done"), "The archived human task differs from its expected state")
    path = f"/boards/{helper.BOARD}/allowed-transitions?" + urlencode({"entity_type": "card", "entity_id": card_id})
    transitions = api("GET", path)
    journey.j.save("prepare-human-transitions.json", transitions)
    require(transitions["current_status"] == "done" and any(
        item["to_status"] == "in_progress" and item["blocked_reason"] is None and "reopen" in item["capabilities"]
        for item in transitions["allowed_transitions"]), "Native lifecycle did not offer an authorized reopen")
    moved = api("POST", f"/cards/{card_id}/move", {"status": "in_progress"})
    require(moved["status"] == "in_progress", "Native reopen did not prepare the archived human Task")
    journey.j.save("prepared-human-card.json", {"before": before["status"], "after": moved["status"],
                                              "card_id": card_id})
    journey.rest.request("prepare-scenario", journey.scenario_path + "/status", "PATCH", {"status": "ready"})


def prepare_browser(browser) -> None:
    browser.call("prepare-new-browser", """
await page.getByRole('group', {name: 'Board views', exact: true}).waitFor({state: 'visible'});
const onboarding = page.getByRole('dialog', {name: 'Welcome to Okto Pulse', exact: true});
const dismissedOnboarding = await onboarding.isVisible();
if (dismissedOnboarding) {
  await onboarding.getByRole('button', {name: 'Close onboarding', exact: true}).click();
  await onboarding.waitFor({state: 'hidden'});
}
const metricsDismissal = page.getByRole('button', {name: 'Not now', exact: true});
await metricsDismissal.waitFor({state: 'visible'});
const sharing = page.getByRole('switch', {name: 'Change metrics sharing', exact: true});
if (await sharing.getAttribute('aria-checked') !== 'false') throw Error('Metrics sharing must remain off');
await metricsDismissal.click();
await metricsDismissal.waitFor({state: 'hidden'});
return {dismissedOnboarding, dismissedMetricsPrompt: true, metricsSharing: false};
""", {})


def installed_browser(helper, config, journal, command):
    class InstalledBrowser(helper.Browser):
        def task(self, base):
            # Kanban uses separate accessible controls for opening and moving a card.
            self.call("open-task", """
await page.goto(c.base_url);
await page.getByRole('group', {name: 'Board views', exact: true}).waitFor({state: 'visible'});
await page.getByRole('button', {name: 'My Board', exact: true}).click();
await page.getByRole('banner').getByText('/ My Board', {exact: true}).waitFor({state: 'visible'});
await page.getByRole('button', {name: 'Tasks', exact: true}).click();
await page.getByRole('textbox', {name: 'Search cards…', exact: true}).fill(c.title);
const card = page.locator('.kanban-card').filter({
  has: page.getByRole('heading', {name: c.title, level: 4, exact: true}),
});
try {
  await card.waitFor({state: 'visible'});
  if (await card.count() !== 1) throw Error('Fixture Card title is ambiguous');
  await card.getByRole('button', {name: 'Open delivery details', exact: true}).click();
  await page.getByRole('region', {name: 'Task delivery', exact: true}).waitFor({state: 'visible'});
  const title = page.getByRole('heading', {name: c.title, level: 2, exact: true});
  return {observed_at: new Date().toISOString(), title: await title.innerText()};
} catch (error) {
  throw Error(`${error.message}\n${await page.getByRole('main').ariaSnapshot()}`);
}
""", {"base_url": self.config["base_url"], "title": base["title"]})

    browser = InstalledBrowser(config, journal)
    browser.command = command
    return browser


def run(args) -> dict:
    evidence = read_json(ROOT / "inventory/r5-historical-r6-fixture-evidence.json")
    archive = evidence["historical_fixture_archive"]["lite_copy_upgrade"]
    source = verify_file(ROOT, archive["final_isolated_fixture"])
    wheel = verify_file(ROOT, archive["installed_wheel"])
    python = Path(sys.executable)
    installed = verify_installed_wheel(wheel, ROOT, python)
    helper = load_journey()
    config = historical_config(helper, args.historical_config, evidence)
    work = args.output_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    session = "lite-r6-" + re.sub(r"[^a-zA-Z0-9_-]", "-", work.name)
    npx = shutil.which("npx.cmd" if os.name == "nt" else "npx")
    require(npx is not None, "Playwright CLI needs npx")
    browser = ["rtk", "proxy", npx, "--offline", "--package", "@playwright/cli", "playwright-cli"]
    command = [*browser, f"-s={session}"]
    prepare_home(python, work, source)
    try:
        with serve(python, work, 1) as (api, _):
            log = work / "serve-1.log"
            origin, = set(re.findall(r"^  App:\s+(http://127\.0\.0\.1:\d+)", log.read_text(encoding="utf-8"), re.MULTILINE))
            config.update(base_url=origin, output_directory=str(work), run_id=session, playwright_command=browser,
                          playwright_cwd=str(work), readiness_timeout_seconds=120, browser_timeout_seconds=180)
            config["provenance"] = {"historical_targets": evidence["fixture_targets"], "installed_wheel": archive["installed_wheel"]}
            journal = helper.Journal(config, args.historical_config, helper.canonical(config))
            journey = helper.InstalledJourney(config, journal)
            journey.rest.opener = build_opener(ProxyHandler({}), helper.NoRedirect())
            journey.browser = installed_browser(helper, config, journal, command)
            helper.verify_provenance = live_frontend_verifier(helper, wheel, log, installed, evidence["fixture_targets"])
            try:
                journey.proofs()
                subprocess.run([*command, "open", origin], cwd=work, check=True, timeout=90)
                prepare_browser(journey.browser)
                journey.browser.board()
                prepare_native_state(helper, journey, api)
                return journey.run()
            except Exception as error:
                journal.save("stopped.json", {"type": type(error).__name__, "message": str(error), "automatic_retry": False})
                raise
            finally:
                with (work / "browser-close.log").open("wb") as close:
                    subprocess.run([*command, "close"], cwd=work, stdout=close, stderr=subprocess.STDOUT, timeout=45)
    finally:
        require(digest(source) == archive["final_isolated_fixture"]["sha256"], "The archived fixture changed")
        for name in ("source", "isolated_copy"):
            verify_file(ROOT, evidence["historical_fixture_archive"][name])


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--historical-config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    result = run(parser.parse_args())
    print(json.dumps({"state": result["state"], "issued": len(result["issued"]), "associations": len(result["associations"])}))


if __name__ == "__main__":
    main()
