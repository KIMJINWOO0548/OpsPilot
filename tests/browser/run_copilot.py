"""Run a Chrome scenario on a fresh, loopback-only copilot workspace."""

import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import url2pathname

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = {
    "review": "copilot_v2.mjs",
    "continuity": "copilot_continuity.mjs",
    "trace": "copilot_trace.mjs",
}
ACCOUNTS = {"AUTHOR": "engineer-1", "REVIEWER": "approver-1", "SUCCESSOR": "approver-2"}
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]


TRACE_AT = datetime(2026, 11, 25, tzinfo=timezone.utc)


def trace_clock():
    return TRACE_AT + timedelta(minutes=30)


def seed_trace(db):
    """At the same effective time, a newly known correction changes the instruction."""
    from fastapi.testclient import TestClient
    from opspilot_x.api import create_app
    from opspilot_x.evidence_store import initialize_evidence

    from conftest import login
    from copilot_fixtures import change_spec, dry_run, register
    from test_copilot_policy_trace import BASE, rule

    def policy(version, action, text, **dates):
        return rule(
            f"SOP-A103-v{version}",
            action,
            source_id="SOP-A103",
            source_version=str(version),
            locator=f"점검 규정 §2 · v{version}",
            text=text,
            checksum=sha256(text.encode()).hexdigest(),
            **dates,
        )

    with TestClient(create_app(db, copilot_phase=3, copilot_clock=trace_clock)) as client:
        login(client, ACCOUNTS["AUTHOR"])
        at = TRACE_AT.isoformat()
        original = change_spec(
            reason="교대 근무 중 설비 점검 주기 단축", effectiveAt=at, knownAsOf=at
        )
        request = register(client, original)
        dry_run(client, request["id"])
        correction = policy(
            3,
            "manual_inspection",
            "교대 시간에는 필터 교체 전에 설비 상태를 수동으로 점검한다.",
            recorded_at=TRACE_AT + timedelta(minutes=12),
            valid_from=TRACE_AT,
            valid_to=trace_clock(),
            supersedes=[BASE],
        )
        latest = policy(
            4,
            "inspection_first",
            "교대 후에는 센서 진단보다 현장 점검을 먼저 진행한다.",
            recorded_at=TRACE_AT + timedelta(minutes=24),
            valid_from=trace_clock(),
            supersedes=[BASE, correction.evidence_id],
        )
        initialize_evidence(db, [correction, latest])
        current = trace_clock().isoformat()
        permission = change_spec(
            "PERMISSION",
            reason="야간 점검 이력 조회를 위한 임시 읽기 권한",
            effectiveAt=current,
            knownAsOf=current,
        )
        saved = register(client, permission, key="trace-permission")
        dry_run(client, saved["id"], key="trace-permission-impact")
        return {
            "OPSPILOT_BROWSER_TRACE_REQUEST": request["id"],
            "OPSPILOT_BROWSER_PERMISSION_REQUEST": saved["id"],
        }


def seed_conflict(db):
    from fastapi.testclient import TestClient
    from opspilot_x.api import create_app

    from conftest import login
    from test_copilot_conflict_receipt import (
        Clock,
        activate,
        at,
        execution,
        observe,
        receipt_url,
        retry_report,
        rule,
    )

    clock = Clock()
    with TestClient(create_app(db, copilot_phase=3, copilot_clock=clock)) as client:
        login(client, ACCOUNTS["AUTHOR"])
        execution_id = activate(client, db, clock)
        late = rule(
            "SOP-A103-NIGHT",
            "manual_inspection",
            recorded_at=at(1),
            valid_from=at(1),
            valid_to=at(1800),
        )
        observe(db, clock, 1, late)
        observe(db, clock, 60)
        final = execution(client, execution_id)
        if final["state"] != "ROLLED_BACK" or final["reason"] != "CONFIRMED_CONFLICT":
            raise RuntimeError("The synthetic conflict did not trigger rollback")
        receipt = receipt_url(final).rsplit("/", 1)[1]
        report = retry_report(client, db, clock, execution_id, receipt)
        if not report.content.startswith(b"%PDF-"):
            raise RuntimeError("The rollback PDF is unavailable")
        return {
            "OPSPILOT_BROWSER_CONFLICT_REQUEST": final["requestId"],
            "OPSPILOT_BROWSER_CONFLICT_SOURCE": late.source_id,
        }


@contextmanager
def workspace(scenario, phase=3):
    # Importing opspilot_x.api initializes a database. Isolate it before importing any helpers.
    clean = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("OPSPILOT_")
        and key.upper() not in {"NODE_OPTIONS", "NODE_PATH", "COPILOT_VERIFY_PHASE"}
    }
    with TemporaryDirectory(prefix="opspilot-browser-") as scratch:
        db = Path(scratch).resolve() / "copilot.sqlite3"
        clean.update(
            OPSPILOT_DB=str(db),
            OPSPILOT_V2_PHASE=str(phase),
            OPSPILOT_WEB_DIR=str(ROOT / "web"),
            PYTHONPATH=str(ROOT / "src"),
        )
        with patch.dict(os.environ, clean, clear=True):
            from opspilot_x.copilot.store import prepare_workspace

            prepare_workspace(db)
            from opspilot_x.api import create_app
            from opspilot_x.auth import create_user

            import conftest

            app = create_app(db, copilot_clock=trace_clock if scenario == "trace" else None)
            if not app.state.copilot or app.state.copilot.phase != phase:
                raise RuntimeError(f"Phase {phase} workspace initialization failed")
            browser = {"COPILOT_VERIFY_PHASE": str(phase), "OPSPILOT_BROWSER_FRESH": "1"}
            # The shared HTTP fixture logs in through conftest.login.
            password = secrets.token_urlsafe(24)
            for slot, username in ACCOUNTS.items():
                create_user(
                    db,
                    username=username,
                    password=password,
                    tenant="demo",
                    team="team_a",
                    role="engineer" if slot == "AUTHOR" else "approver",
                )
                browser[f"OPSPILOT_BROWSER_{slot}"] = username
                browser[f"OPSPILOT_BROWSER_{slot}_PASSWORD"] = password
            with patch.object(conftest, "PASSWORD", password):
                if scenario == "continuity":
                    browser.update(seed_conflict(db))
                elif scenario == "trace":
                    browser.update(seed_trace(db))
            yield db, app, browser


@contextmanager
def loopback(app):
    import uvicorn

    with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
        listener.bind(("127.0.0.1", 0))
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            proxy_headers=False,
            access_log=False,
            log_level="warning",
            timeout_graceful_shutdown=5,
        )
        server = uvicorn.Server(config)
        serving = pool.submit(server.run, sockets=[listener])
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if serving.done() or time.monotonic() >= deadline:
                    raise RuntimeError("Local server did not start")
                time.sleep(0.05)
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            server.should_exit = True
            serving.result(timeout=15)


def playwright_module():
    url = urlsplit(os.environ.get("OPSPILOT_BROWSER_PLAYWRIGHT", ""))
    if url.scheme != "file" or url.netloc or url.query or url.fragment:
        raise ValueError("Set OPSPILOT_BROWSER_PLAYWRIGHT to a local file:/// module URL")
    path = Path(url2pathname(url.path))
    if not path.is_absolute() or path.anchor.startswith(("//", "\\\\")) or not path.is_file():
        raise ValueError("Playwright must be an existing local module")
    return path.as_uri()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=SCENARIOS)
    parser.add_argument("--phase", type=int, choices=(1, 2, 3), default=3, help="Review phase")
    parser.add_argument("--captures", type=Path, help="New local folder for scenario screenshots")
    args = parser.parse_args()
    if args.phase != 3 and args.scenario != "review":
        parser.error("Only the review scenario supports Phase 1 or 2")
    if not (ROOT / "web/dist/index.html").is_file() or not (ROOT / "web/dist/assets").is_dir():
        parser.error("Build web/dist before running the scenario")
    node = shutil.which("node")
    if not node:
        parser.error("Put Node.js 24 on PATH")
    try:
        module = playwright_module()
        with (
            workspace(args.scenario, args.phase) as (db, app, browser),
            loopback(app) as url,
            ExitStack() as stack,
        ):
            if not subprocess.check_output([node, "--version"]).startswith(b"v24."):
                parser.error("Put Node.js 24 on PATH")
            if args.captures:
                folder = args.captures.absolute()
                if folder.anchor.startswith(("//", "\\\\")):
                    parser.error("Use a local capture directory")
                folder.mkdir(parents=True, exist_ok=False)
                browser["OPSPILOT_VERIFY_DIR"] = str(folder)
            browser.update(OPSPILOT_BROWSER_PLAYWRIGHT=module, OPSPILOT_BROWSER_URL=url)
            worker = None
            if args.scenario == "review" and args.phase == 3:
                command = [
                    sys.executable,
                    "-m",
                    "opspilot_x.copilot.worker",
                    "--db",
                    str(db),
                    "--poll",
                ]
                worker = stack.enter_context(subprocess.Popen(command, cwd=ROOT))
                stack.callback(worker.terminate)
            subprocess.run(
                [node, str(Path(__file__).with_name(SCENARIOS[args.scenario]))],
                cwd=ROOT,
                env={**os.environ, **browser},
                timeout=420,
                check=True,
            )
            if worker and worker.poll() is not None:
                raise RuntimeError("The review worker exited early")
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
