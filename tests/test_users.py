import importlib.util
from pathlib import Path

import pytest

from invoice_extractor.db import ProcessingLog
from invoice_extractor.users import UserError, UserStore


def store(tmp_path):
    return UserStore(ProcessingLog(f"sqlite:///{tmp_path}/log.db").engine)


def test_add_and_login_any_case(tmp_path):
    s = store(tmp_path)
    assert s.count() == 0
    s.add("  Ali ", "Ali Ahmad")
    u = s.login("ALI")
    assert (u.username, u.display_name, u.role, u.active) == ("ali", "Ali Ahmad", "user", True)
    assert s.get("ali").last_login_at is not None
    assert s.login("nobody") is None


def test_disabled_user_cannot_log_in(tmp_path):
    s = store(tmp_path)
    s.add("mei", "Mei")
    s.set_active("mei", False)
    assert s.login("mei") is None
    s.set_active("mei", True)
    assert s.login("mei").username == "mei"


@pytest.mark.parametrize("bad", ["", "a", "has space", "-dash", "x" * 31, "ali@co"])
def test_invalid_usernames_rejected(tmp_path, bad):
    with pytest.raises(UserError):
        store(tmp_path).add(bad, "Someone")


def test_duplicate_role_and_rename(tmp_path):
    s = store(tmp_path)
    s.add("zz", "Zong", role="admin")
    with pytest.raises(UserError, match="already exists"):
        s.add("ZZ", "Other")
    with pytest.raises(UserError):
        s.set_role("zz", "boss")
    assert s.get("zz").is_admin
    assert s.set_display_name("zz", "Zong Zheng").display_name == "Zong Zheng"
    with pytest.raises(UserError, match="No user"):
        s.set_active("ghost", False)
    assert [u.username for u in s.list()] == ["zz"]


def test_users_live_beside_the_log(tmp_path):
    lg = ProcessingLog(f"sqlite:///{tmp_path}/log.db")
    UserStore(lg.engine).add("ali", "Ali")
    assert lg.search() == []                      # log tables still there and empty


def test_manage_users_script(tmp_path, monkeypatch, capsys):
    path = Path(__file__).parents[1] / "scripts" / "manage_users.py"
    spec = importlib.util.spec_from_file_location("manage_users", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "settings", type("S", (), {"log_db_url": f"sqlite:///{tmp_path}/log.db"})())
    assert mod.main(["add", "ali", "Ali Ahmad"]) == 0
    assert mod.main(["add", "ali", "Again"]) == 1
    assert mod.main(["disable", "ali"]) == 0
    assert mod.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "Created 'ali'" in out and "DISABLED" in out
