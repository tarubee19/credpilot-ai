"""Command line: migrate, seed, ask, import-sec, serve, export-data."""
import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="credpilot")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="apply database migrations")
    seed = sub.add_parser("seed", help="load the synthetic environment")
    seed.add_argument("--reset", action="store_true", help="DELETE all data first")
    ask = sub.add_parser("ask", help="run one question through the workflow")
    ask.add_argument("question")
    ask.add_argument("--email", default="analyst@demo.local")
    sec = sub.add_parser("import-sec", help="import companies from SEC EDGAR")
    sec.add_argument("ciks", type=int, nargs="+")
    sec.add_argument("--org", default="Demo Bank")
    serve = sub.add_parser("serve", help="run the API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    admin = sub.add_parser("create-admin", help="create the first administrator of an organisation; "
                           "password from CREDPILOT_ADMIN_PASSWORD or a prompt")
    admin.add_argument("--org", required=True)
    admin.add_argument("--email", required=True)
    sub.add_parser("ensure-roles", help="recreate the read-only database roles (after a restore or a "
                   "secret rotation)")
    export = sub.add_parser("export-data", help="write the synthetic documents and records to a folder")
    export.add_argument("directory")
    args = parser.parse_args(argv)

    if args.command == "serve":
        import uvicorn

        uvicorn.run("credpilot.api.main:app", host=args.host, port=args.port)
        return 0
    if args.command == "export-data":
        from pathlib import Path

        from .data import render, synthetic

        out = Path(args.directory)
        records = synthetic.company_records()
        for org in ("demo", "other"):
            (out / org).mkdir(parents=True, exist_ok=True)
            for doc in render.document_set(records, org):
                (out / org / doc["filename"]).write_bytes(doc["data"])
        (out / "companies.json").write_text(json.dumps(records, default=str, indent=1), encoding="utf-8")
        print(f"written to {out}")
        return 0

    from sqlalchemy import select

    from . import db as database
    from .data import load

    if args.command == "migrate":
        load.migrate()
        print("database is at the latest revision")
    elif args.command == "seed":
        if args.reset:
            load.migrate()
            load.reset()
        print(json.dumps(load.seed()))
        print("Demo password: CREDPILOT_DEMO_PASSWORD, or var/demo_password.txt")
    elif args.command == "create-admin":
        import getpass
        import os

        from . import accounts
        from .models import Organisation
        from .security import audit

        password = os.getenv("CREDPILOT_ADMIN_PASSWORD") or getpass.getpass("Password: ")
        load.migrate()
        with database.session() as db:
            organisation = db.scalar(select(Organisation).where(Organisation.name == args.org))
            if organisation is None:
                organisation = Organisation(name=args.org)
                db.add(organisation)
                db.flush()
            try:
                created = accounts.create_user(db, organisation.id, args.email, password, "admin")
            except accounts.AccountError as exc:
                print(exc, file=sys.stderr)
                return 1
            audit(db, organisation.id, None, "user.create", target_user_id=created.id, role="admin", via="cli")
            db.commit()
            org_id = organisation.id
        database.ensure_reader_role(org_id)
        print(f"administrator created for {args.org}")
    elif args.command == "ensure-roles":
        from .models import Organisation

        with database.session() as db:
            ids = list(db.scalars(select(Organisation.id)))
        for ident in ids:
            database.ensure_reader_role(ident)
        print(f"read-only roles ensured for {len(ids)} organisation(s)")
    elif args.command == "ask":
        from .agents import service
        from .models import User

        with database.session() as db:
            user = db.scalar(select(User).where(User.email == args.email))
        if user is None:
            print("unknown user; run `credpilot seed` first", file=sys.stderr)
            return 1
        from .llm.provider import LLMConfigError

        try:
            print(service.run(user.org_id, user.id, args.question)["answer"])
        except LLMConfigError as exc:
            print(f"language model unavailable: {exc}", file=sys.stderr)
            return 1
    elif args.command == "import-sec":
        from .data import sec as sec_import
        from .models import Organisation

        with database.session() as db:
            org = db.scalar(select(Organisation).where(Organisation.name == args.org))
        if org is None:
            print(f"unknown organisation {args.org!r}", file=sys.stderr)
            return 1
        failed = 0
        for cik in args.ciks:
            try:
                print(json.dumps(sec_import.import_company(org.id, cik)))
            except sec_import.SecError as exc:
                failed += 1
                print(exc, file=sys.stderr)
        return 1 if failed else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
