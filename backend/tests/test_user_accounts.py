import pytest
from app import user_accounts as accounts


def setup_account_env(monkeypatch,tmp_path):
    monkeypatch.setenv("LEARNING_DB_PATH",str(tmp_path/"accounts.sqlite3"))
    monkeypatch.setenv("APP_SESSION_SECRET","test-secret-that-is-long-enough-32-bytes")
    monkeypatch.setattr(accounts,"_mongo",lambda:None)


def test_registration_hashes_password_and_authenticates(monkeypatch,tmp_path):
    setup_account_env(monkeypatch,tmp_path)
    user=accounts.register("Trader@example.com","correct horse battery staple")
    assert user["email"]=="trader@example.com"
    assert "password_hash" not in user
    assert accounts.authenticate("TRADER@example.com","correct horse battery staple")["id"]==user["id"]
    assert accounts.authenticate("trader@example.com","wrong password") is None


def test_registration_rejects_weak_password_and_duplicate_email(monkeypatch,tmp_path):
    setup_account_env(monkeypatch,tmp_path)
    with pytest.raises(ValueError): accounts.register("a@example.com","short")
    accounts.register("a@example.com","correct horse battery staple")
    with pytest.raises(ValueError): accounts.register("A@example.com","another secure password")


def test_signed_session_expires_and_rejects_tampering(monkeypatch,tmp_path):
    setup_account_env(monkeypatch,tmp_path)
    user=accounts.register("b@example.com","correct horse battery staple")
    token=accounts.issue_token(user)
    assert accounts.verify_token(token)["id"]==user["id"]
    with pytest.raises(ValueError): accounts.verify_token(token+"tampered")
    monkeypatch.setenv("APP_SESSION_SECRET","")
    with pytest.raises(RuntimeError): accounts.issue_token(user)


def test_workspaces_are_isolated_by_user(monkeypatch,tmp_path):
    setup_account_env(monkeypatch,tmp_path)
    one=accounts.register("one@example.com","correct horse battery staple")
    two=accounts.register("two@example.com","correct horse battery staple")
    accounts.save_workspace(one["id"],"Private A",{"symbol":"NIFTY 50"})
    accounts.save_workspace(two["id"],"Private B",{"symbol":"BANKNIFTY"})
    assert [x["name"] for x in accounts.list_workspaces(one["id"])]==["Private A"]
    assert [x["name"] for x in accounts.list_workspaces(two["id"])]==["Private B"]


def test_workspace_input_limits(monkeypatch,tmp_path):
    setup_account_env(monkeypatch,tmp_path)
    user=accounts.register("c@example.com","correct horse battery staple")
    with pytest.raises(ValueError): accounts.save_workspace(user["id"],"",{})
    with pytest.raises(ValueError): accounts.save_workspace(user["id"],"x"*81,{})
    with pytest.raises(ValueError): accounts.save_workspace(user["id"],"Large",{"data":"x"*21000})
