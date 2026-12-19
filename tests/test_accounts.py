"""Accounts, sessions, lockout, document permissions and tenant isolation."""
import pytest

from tests.conftest import PASSWORD

NEW_PASSWORD = "correct-horse-battery-9"


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _headers(client, email, password):
    return {"Authorization": f"Bearer {_login(client, email, password).json()['access_token']}"}


def _create(client, tokens, email, role="viewer", password=NEW_PASSWORD):
    r = client.post("/api/users", headers=tokens["admin"],
                    json={"email": email, "password": password, "role": role})
    assert r.status_code == 201, r.text
    return r.json()


def test_only_admins_manage_users(client, tokens):
    body = {"email": "x1@demo.local", "password": NEW_PASSWORD, "role": "admin"}
    for who in ("viewer", "analyst", "other"):
        assert client.post("/api/users", headers=tokens[who], json=body).status_code == 403
        assert client.get("/api/users", headers=tokens[who]).status_code == 403


@pytest.mark.parametrize("email,password", [
    ("short@demo.local", "abc123"), ("aaaa@demo.local", "aaaaaaaaaaaaaa"), ("not-an-email", NEW_PASSWORD),
    ("admin@demo.local", NEW_PASSWORD), ("analyst@other.local", NEW_PASSWORD),
])
def test_weak_or_duplicate_accounts_are_refused(client, tokens, email, password):
    r = client.post("/api/users", headers=tokens["admin"],
                    json={"email": email, "password": password, "role": "viewer"})
    assert r.status_code == 422


def test_passwords_are_hashed_and_never_returned(client, tokens, seeded):
    from credpilot import db as database
    from credpilot.models import User

    made = _create(client, tokens, "hash@demo.local")
    with database.session() as db:
        stored = db.get(User, made["id"]).password_hash
    assert stored.startswith("scrypt$") and NEW_PASSWORD not in stored
    assert "password" not in str(client.get("/api/users", headers=tokens["admin"]).json())


def test_logout_and_password_change_end_old_sessions(client, tokens):
    _create(client, tokens, "session@demo.local")
    first = _headers(client, "session@demo.local", NEW_PASSWORD)
    assert client.post("/api/auth/logout", headers=first).status_code == 200
    assert client.get("/api/me", headers=first).status_code == 401
    second = _headers(client, "session@demo.local", NEW_PASSWORD)
    wrong = client.post("/api/auth/password", headers=second,
                        json={"current_password": "no", "new_password": "another-long-pass-77"})
    assert wrong.status_code == 403
    changed = client.post("/api/auth/password", headers=second,
                          json={"current_password": NEW_PASSWORD, "new_password": "another-long-pass-77"})
    assert changed.status_code == 200
    assert client.get("/api/me", headers=second).status_code == 401
    assert _login(client, "session@demo.local", NEW_PASSWORD).status_code == 401
    assert _login(client, "session@demo.local", "another-long-pass-77").status_code == 200


def test_disabling_and_demoting_take_effect_at_once(client, tokens):
    made = _create(client, tokens, "role@demo.local", role="analyst")
    held = _headers(client, "role@demo.local", NEW_PASSWORD)
    url = f"/api/users/{made['id']}"
    assert client.patch(url, headers=tokens["admin"], json={"role": "viewer"}).status_code == 200
    assert client.get("/api/me", headers=held).status_code == 401
    held = _headers(client, "role@demo.local", NEW_PASSWORD)
    assert client.patch(url, headers=tokens["admin"], json={"active": False}).status_code == 200
    assert client.get("/api/me", headers=held).status_code == 401
    assert _login(client, "role@demo.local", NEW_PASSWORD).status_code == 401
    me = next(u for u in client.get("/api/users", headers=tokens["admin"]).json()
              if u["email"] == "admin@demo.local")
    assert client.patch(f"/api/users/{me['id']}", headers=tokens["admin"],
                        json={"active": False}).status_code == 422


def test_lockout_after_repeated_failures(client, tokens):
    _create(client, tokens, "lock@demo.local")
    for _ in range(5):
        assert _login(client, "lock@demo.local", "wrong-password-1").status_code == 401
    assert _login(client, "lock@demo.local", NEW_PASSWORD).status_code == 401  # locked
    listed = client.get("/api/users", headers=tokens["admin"]).json()
    assert next(u for u in listed if u["email"] == "lock@demo.local")["locked"]
    actions = [a["action"] for a in client.get("/api/audit", headers=tokens["admin"]).json()]
    assert "auth.login_failed" in actions


def test_administrators_cannot_reach_another_organisation(client, tokens, seeded):
    other_user = seeded["users"]["analyst@other.local"][1]
    r = client.patch(f"/api/users/{other_user}", headers=tokens["admin"], json={"active": False})
    assert r.status_code == 404
    emails = {u["email"] for u in client.get("/api/users", headers=tokens["admin"]).json()}
    assert not any(e.endswith("@other.local") for e in emails)


SECRET_MEMO = (b"Board memo\nThe zephyrine refinancing covenant for ABC Ltd will be renegotiated "
               b"with a ceiling of 77 million.\n")


def test_restricted_document_is_invisible_to_other_users(client, tokens, seeded):
    abc = seeded["companies"]["ABC Ltd"]
    made = client.post("/api/documents", headers=tokens["admin"],
                       files={"file": ("memo.txt", SECRET_MEMO, "text/plain")},
                       data={"title": "Board memo on covenant", "doc_type": "memo", "company_id": abc,
                             "effective_from": "2026-01-01"}).json()
    version, document = made["id"], made["document_id"]
    client.patch(f"/api/document-versions/{version}", headers=tokens["admin"], json={"status": "approved"})
    question = {"question": "What is the zephyrine refinancing covenant ceiling for ABC Ltd?"}
    open_run = client.post("/api/query", headers=tokens["analyst"], json=question).json()
    assert "zephyrine" in str(open_run["evidence"]).lower()

    url = f"/api/documents/{document}/access"
    assert client.put(url, headers=tokens["analyst"], json={"restricted": True}).status_code == 403
    assert client.put(url, headers=tokens["admin"], json={"restricted": True}).status_code == 200

    for path in (f"/api/document-versions/{version}/chunks", f"/api/document-versions/{version}/file",
                 f"/api/workflows/{open_run['workflow_id']}"):
        assert client.get(path, headers=tokens["viewer"]).status_code == 404, path
    listed = client.get("/api/documents", headers=tokens["viewer"]).json()
    assert document not in [d["id"] for d in listed]
    hidden_run = client.post("/api/query", headers=tokens["viewer"], json=question).json()
    assert "zephyrine refinancing covenant for" not in str(
        [hidden_run["answer"], hidden_run["evidence"], hidden_run["citations"]]).lower()
    again = client.post("/api/documents", headers=tokens["analyst"],
                        files={"file": ("copy.txt", SECRET_MEMO, "text/plain")},
                        data={"title": "Copy of memo"})
    assert again.status_code == 409 and "zephyrine" not in again.text.lower()

    viewer_id = seeded["users"]["viewer@demo.local"][1]
    client.put(url, headers=tokens["admin"], json={"restricted": True, "user_ids": [viewer_id]})
    download = client.get(f"/api/document-versions/{version}/file", headers=tokens["viewer"])
    assert download.status_code == 200 and download.content == SECRET_MEMO
    assert client.get(f"/api/document-versions/{version}/file",
                      headers=tokens["analyst"]).status_code == 404
    outsider = seeded["users"]["analyst@other.local"][1]
    assert client.put(url, headers=tokens["admin"],
                      json={"restricted": True, "user_ids": [outsider]}).status_code == 404
    client.put(url, headers=tokens["admin"], json={"restricted": False})
    client.patch(f"/api/document-versions/{version}", headers=tokens["admin"], json={"status": "rejected"})


def test_policies_cannot_be_restricted(client, tokens):
    documents = client.get("/api/documents", headers=tokens["admin"]).json()
    policy = next(d for d in documents if d["doc_type"] == "lending_policy")
    r = client.put(f"/api/documents/{policy['id']}/access", headers=tokens["admin"],
                   json={"restricted": True})
    assert r.status_code == 422


def test_unexpected_errors_reveal_nothing(client, tokens, monkeypatch):
    from credpilot.policy import temporal

    def boom(*_):
        raise RuntimeError("internal detail: password=hunter2")

    monkeypatch.setattr(temporal, "resolve", boom)
    r = client.get("/api/policy", headers=tokens["viewer"])
    assert r.status_code == 500
    assert r.json()["detail"] == "internal error" and "hunter2" not in r.text


def test_production_refuses_unsafe_settings(monkeypatch):
    from credpilot.config import Settings

    base = {"env": "production", "database_url": "postgresql://x/y", "jwt_secret": "s" * 40}
    with pytest.raises(RuntimeError, match="CORS"):
        Settings(**base, cors_origins="*").validate_runtime()
    with pytest.raises(RuntimeError, match="32"):
        Settings(**{**base, "jwt_secret": "short"}).validate_runtime()


def test_login_still_works_for_seeded_users(client):
    assert _login(client, "admin@demo.local", PASSWORD).status_code == 200
