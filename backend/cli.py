"""Command line: ``jku-hub <command>`` (or ``python -m backend.cli <command>``)."""

from __future__ import annotations

import argparse
import getpass
import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import anthropic
from sqlmodel import Session

from backend.ai.key import delete_api_key, make_client, set_api_key
from backend.auth.engine import PASSWORD_KEY, USERNAME_KEY, AuthEngine, LoginFailed
from backend.auth.session import AutoLoginGuard, SessionStore
from backend.connectors import feeds
from backend.connectors.base import Connector, ConnectorError, Health
from backend.connectors.curriculum.connector import CurriculumConnector
from backend.connectors.kusss.connector import KusssIcalConnector
from backend.connectors.mensa.connector import MensaConnector
from backend.connectors.moodle.connector import (
    MoodleAjaxConnector,
    MoodleContentConnector,
    MoodleIcalConnector,
)
from backend.connectors.myjku.connector import MyJkuConnector
from backend.core.config import Settings
from backend.core.db import make_engine
from backend.core.http import PoliteClient
from backend.core.models import ConnectorState, from_db
from backend.core.paths import data_dir
from backend.core.secrets import MasterKeyError, check_master_key, delete_credential, set_credential
from backend.notify.job import TOKEN_KEY, Notifier
from backend.sync.runner import SyncRunner


def build_runner() -> SyncRunner:
    store = SessionStore()
    connectors: list[Connector] = [
        KusssIcalConnector(),
        MoodleIcalConnector(),
        MoodleAjaxConnector(),
        MyJkuConnector(),
        CurriculumConnector(Settings().curriculum_page),
        MensaConnector(),
    ]
    if Settings().moodle_content:
        connectors.append(MoodleContentConnector())
    return SyncRunner(make_engine(), connectors, store, AuthEngine(store, AutoLoginGuard()))


def _ask_twice(label: str) -> str:
    first = getpass.getpass(f"{label}: ")
    if first != getpass.getpass(f"{label} (again): "):
        raise SystemExit("the two entries differ")
    if not first:
        raise SystemExit("empty input")
    return first


def cmd_set_ui_password(_: argparse.Namespace) -> None:
    from backend.api import security

    try:
        security.set_ui_password(_ask_twice("New UI password"))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    security.end_all_sessions(make_engine())
    print("UI password set; existing UI sessions were ended.")


def cmd_set_credentials(_: argparse.Namespace) -> None:
    username = input("JKU username (k followed by 8 digits): ").strip()
    if not username:
        raise SystemExit("empty input")
    set_credential(USERNAME_KEY, username)
    set_credential(PASSWORD_KEY, _ask_twice("JKU password"))
    AutoLoginGuard().reset()
    print("Stored in the OS keyring.")


def cmd_set_ntfy_token(_: argparse.Namespace) -> None:
    token = getpass.getpass("ntfy access token (empty: remove it): ").strip()
    if token:
        set_credential(TOKEN_KEY, token)
        print("Stored in the OS keyring.")
    else:
        delete_credential(TOKEN_KEY)
        print("Removed the ntfy token.")


# tests replace this with a client on a mock transport
anthropic_client: Callable[[str], anthropic.Anthropic] = make_client


def cmd_set_anthropic_key(_: argparse.Namespace) -> None:
    """Store the key only after Anthropic accepted it for the configured chat model."""
    key = getpass.getpass("Anthropic API key (not shown): ").strip()
    if not key:
        raise SystemExit("empty input")
    if not (key.isascii() and key.isprintable()) or " " in key:
        raise SystemExit("that is not an Anthropic API key; nothing was stored")
    model = Settings().chat_model
    try:
        with anthropic_client(key) as client:
            client.with_options(timeout=30.0).models.retrieve(model)
    except anthropic.AuthenticationError:
        raise SystemExit("Anthropic rejected this key; nothing was stored") from None
    except (anthropic.NotFoundError, anthropic.PermissionDeniedError):
        raise SystemExit(
            f"the key works, but the model {model} is not available to it "
            "(JKU_HUB_CHAT_MODEL picks another); nothing was stored"
        ) from None
    except anthropic.APIStatusError as exc:
        raise SystemExit(
            f"Anthropic answered with HTTP {exc.status_code}; try again later. Nothing was stored"
        ) from None
    except anthropic.APIConnectionError:
        raise SystemExit("cannot reach api.anthropic.com; nothing was stored") from None
    set_api_key(key)
    print(f"Anthropic API key stored (checked with the model {model}).")


def cmd_delete_anthropic_key(_: argparse.Namespace) -> None:
    delete_api_key()
    print("Removed the Anthropic API key (if one was stored).")


def cmd_forget_credentials(_: argparse.Namespace) -> None:
    delete_credential(USERNAME_KEY)
    delete_credential(PASSWORD_KEY)
    SessionStore().clear()
    print("Removed JKU credentials and the stored session.")


def cmd_new_master_key(_: argparse.Namespace) -> None:
    from cryptography.fernet import Fernet

    # printed once for the owner to store as the server's key file; nothing is saved here
    print(Fernet.generate_key().decode())


def cmd_login(args: argparse.Namespace) -> None:
    engine = AuthEngine(SessionStore(), AutoLoginGuard())
    background = args.unattended or Settings().headless
    try:
        # typed by the owner: one attempt even if an earlier automatic login was blocked
        services = engine.login(headed=not background, owner_requested=background)
    except LoginFailed as exc:
        raise SystemExit(f"login failed: {exc}") from exc
    print("logged in:", ", ".join(services))


def cmd_discover_feeds(_: argparse.Namespace) -> None:
    store = SessionStore()
    if not store.exists():
        raise SystemExit("log in first: jku-hub login")
    with PoliteClient(cookies=store.cookies()) as http:
        try:
            count = feeds.discover_kusss(http)
            print(f"KUSSS: {count} existing calendar link(s) stored")
            feeds.discover_moodle(http)
            print("Moodle: calendar link stored")
        except ConnectorError as exc:
            raise SystemExit(str(exc)) from exc
    if not count:
        print("Create a calendar link once in KUSSS (Terminexport), then run this again.")


def cmd_sync(args: argparse.Namespace) -> None:
    runner = build_runner()
    names = args.connectors or list(runner.connectors)
    failed = False
    for name in names:
        if name not in runner.connectors:
            raise SystemExit(f"unknown connector {name}; known: {', '.join(runner.connectors)}")
        health = runner.run(name, accept_removals=args.accept_removals)
        with Session(runner.engine) as s:
            state = s.get(ConnectorState, name)
            print(
                f"{name}: {health.value}",
                f"({state.last_error})" if state and state.last_error else "",
            )
        failed = failed or health is not Health.OK
    raise SystemExit(1 if failed else 0)


NOTIFY_EVERY_S = 600


def schedule_jobs(
    scheduler: Any, runner: SyncRunner, notifier: Notifier, settings: Settings, now: datetime
) -> None:
    """One job per connector (sync, then notifications); reminders every 10 minutes."""

    def sync_and_notify(name: str) -> None:
        runner.run(name)
        notifier.run()

    with Session(runner.engine) as s:
        for i, (name, connector) in enumerate(runner.connectors.items()):
            state = s.get(ConnectorState, name)
            last = from_db(state.last_success_at) if state and state.last_success_at else None
            due = last + timedelta(seconds=connector.interval_s) if last else now
            scheduler.add_job(
                sync_and_notify,
                "interval",
                args=[name],
                id=name,
                seconds=connector.interval_s,
                jitter=connector.interval_s // 10,
                next_run_time=max(due, now + timedelta(seconds=10 + 15 * i)),
                coalesce=True,
                max_instances=1,
            )
    if settings.ntfy_url:
        # time-based reminders (deadline in 6 h, ...) also come between syncs
        scheduler.add_job(
            notifier.run,
            "interval",
            id="notifications",
            seconds=NOTIFY_EVERY_S,
            jitter=60,
            next_run_time=now + timedelta(seconds=30),
            coalesce=True,
            max_instances=1,
        )


def cmd_serve(_: argparse.Namespace) -> None:
    import uvicorn
    from apscheduler.schedulers.background import BackgroundScheduler

    from backend.api.app import Runtime, create_app

    settings = Settings()
    if settings.headless and not os.path.ismount(data_dir()):
        logging.getLogger("jkuhub").warning(
            "the data folder %s is not a volume: everything stored is lost when the container is "
            "replaced (on Coolify: add a Volume Mount for it, see docs/deploy.md)",
            data_dir(),
        )
    runner = build_runner()
    notifier = Notifier(runner.engine, settings)
    scheduler: Any = BackgroundScheduler(timezone="UTC")

    def start() -> None:
        schedule_jobs(scheduler, runner, notifier, settings, datetime.now(UTC))
        scheduler.start()

    def next_run(name: str) -> datetime | None:
        job = scheduler.get_job(name)
        return job.next_run_time if job else None

    app = create_app(
        Runtime(
            engine=runner.engine,
            runner=runner,
            settings=settings,
            next_run=next_run,
            start_scheduler=start,
            stop_scheduler=lambda: scheduler.shutdown(wait=False) if scheduler.running else None,
            after_sync=notifier.run,
        )
    )
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning", access_log=False)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    for name in ("httpx", "httpx2", "httpcore", "anthropic", "apscheduler"):
        logging.getLogger(name).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(prog="jku-hub")
    sub = parser.add_subparsers(required=True)
    for name, func, text in (
        ("set-ui-password", cmd_set_ui_password, "protect the local UI"),
        ("set-credentials", cmd_set_credentials, "store the JKU login in the OS keyring"),
        ("forget-credentials", cmd_forget_credentials, "remove the JKU login and session"),
        ("set-ntfy-token", cmd_set_ntfy_token, "store an ntfy access token in the OS keyring"),
        ("set-anthropic-key", cmd_set_anthropic_key, "check and store an Anthropic API key"),
        ("delete-anthropic-key", cmd_delete_anthropic_key, "remove the Anthropic API key"),
        ("discover-feeds", cmd_discover_feeds, "find the KUSSS and Moodle calendar links"),
        ("serve", cmd_serve, "run the app"),
        ("new-master-key", cmd_new_master_key, "print a new key for a server's key file"),
    ):
        sub.add_parser(name, help=text).set_defaults(func=func)
    login = sub.add_parser("login", help="log in to JKU (opens a browser window)")
    login.add_argument("--unattended", action="store_true", help="use the stored credentials")
    login.set_defaults(func=cmd_login)
    sync = sub.add_parser("sync", help="sync now")
    sync.add_argument("connectors", nargs="*")
    sync.add_argument("--accept-removals", action="store_true", help="believe a mass removal")
    sync.set_defaults(func=cmd_sync)
    args = parser.parse_args()
    try:
        if args.func is not cmd_new_master_key:
            check_master_key()
        args.func(args)
    except MasterKeyError as exc:
        raise SystemExit(f"jku-hub: {exc}") from None


if __name__ == "__main__":
    main()
