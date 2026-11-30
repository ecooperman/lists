"""The numbers the dashboard's stats pages read: administrators only, counts and dates only, everyone's accounts."""
from app import models
from app.database import SessionLocal
from tests.test_access import make_item, make_list, share


def test_only_the_administrator_can_read_the_stats(alice, admin):
    assert alice.get("/api/admin/stats").status_code == 403
    assert admin.get("/api/admin/stats").status_code == 200


def test_the_stats_count_each_persons_lists_and_items_without_showing_any_of_them(admin, alice, bob):
    mine = make_list(alice, "SECRET LIST")
    make_item(alice, mine["id"], "SECRET ITEM")
    make_item(alice, mine["id"], "another")
    share(alice, mine["id"], bob, "view")
    body = admin.get("/api/admin/stats")
    accounts = {a["email"]: a for a in body.json()["accounts"]}
    assert accounts["alice@example.com"]["counts"]["lists"] == 1 and accounts["alice@example.com"]["counts"]["items added"] == 2
    assert accounts["bob@example.com"]["counts"]["lists"] == 0 and accounts["bob@example.com"]["counts"]["lists shared with them"] == 1
    assert accounts["alice@example.com"]["last_activity_at"] is not None
    assert "SECRET LIST" not in body.text and "SECRET ITEM" not in body.text


def test_using_the_app_notes_when_a_person_was_last_seen(alice, db):
    assert alice.get("/api/lists").status_code == 200
    user = db.query(models.User).filter(models.User.email == "alice@example.com").one()
    assert user.active_days == 1 and user.last_seen_at is not None


def test_the_dashboards_account_check_is_not_the_person_being_here(alice, db):
    plain = alice.headers
    alice.headers = {**plain, "X-Brassworks-Probe": "1"}
    assert alice.get("/api/me").status_code == 200
    alice.headers = plain
    user = db.query(models.User).filter(models.User.email == "alice@example.com").one()
    assert user.last_seen_at is None and not user.active_days  # the dashboard looking is not use
    assert alice.get("/api/me").status_code == 200
    db.expire_all()
    assert db.query(models.User).filter(models.User.email == "alice@example.com").one().active_days == 1  # but the person is


def test_a_persons_first_visit_of_the_day_is_reported_to_the_dashboard_as_lists(alice, monkeypatch):
    """So the Usage page's daily chart has a count for Lists (shared_python.usage.LastSeen(app=...))."""
    from shared_python import settings, usage

    told = []
    monkeypatch.setattr(settings, "DASHBOARD_API_BASE", "http://127.0.0.1:8090")
    monkeypatch.setattr(usage, "_send_active_day", lambda app, email, day: told.append((app, email, day)))
    monkeypatch.setattr(usage.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: target(*args)})())
    assert alice.get("/api/lists").status_code == 200
    assert alice.get("/api/lists").status_code == 200
    assert [(app, email) for app, email, _day in told] == [("lists", "alice@example.com")]  # once, not per request


def test_an_item_a_collaborator_adds_or_checks_off_counts_for_them_not_for_the_owner(admin, alice, bob):
    mine = make_list(alice, "Trip")
    share(alice, mine["id"], bob, "edit")
    theirs = make_item(bob, mine["id"], "Tent")
    make_item(alice, mine["id"], "Stove")
    assert bob.patch(f"/api/items/{theirs['id']}", {"done": True}).status_code == 200
    counts = {a["email"]: a["counts"] for a in admin.get("/api/admin/stats").json()["accounts"]}
    assert counts["alice@example.com"]["items added"] == 1 and counts["bob@example.com"]["items added"] == 1
    assert counts["alice@example.com"]["items checked off"] == 0 and counts["bob@example.com"]["items checked off"] == 1


def test_unchecking_an_item_takes_the_credit_back(admin, alice, bob):
    mine = make_list(alice, "Trip")
    share(alice, mine["id"], bob, "edit")
    item = make_item(alice, mine["id"], "Tent")
    bob.patch(f"/api/items/{item['id']}", {"done": True})
    bob.patch(f"/api/items/{item['id']}", {"done": False})
    counts = {a["email"]: a["counts"] for a in admin.get("/api/admin/stats").json()["accounts"]}
    assert counts["bob@example.com"]["items checked off"] == 0 and counts["alice@example.com"]["items checked off"] == 0


def test_items_from_before_authors_were_recorded_count_for_the_lists_owner(admin, alice, bob, db):
    mine = make_list(alice, "Old list")
    share(alice, mine["id"], bob, "edit")
    item = make_item(bob, mine["id"], "Old item")
    row = db.get(models.Item, item["id"])
    row.created_by_id = None
    db.commit()
    counts = {a["email"]: a["counts"] for a in admin.get("/api/admin/stats").json()["accounts"]}
    assert counts["alice@example.com"]["items added"] == 1 and counts["bob@example.com"]["items added"] == 0


def test_importing_items_credits_the_person_who_imported_them(admin, alice, bob):
    mine = make_list(alice, "Trip")
    share(alice, mine["id"], bob, "edit")
    assert bob.post(f"/api/lists/{mine['id']}/items/import", {"text": "- one\n- two"}).status_code == 200
    counts = {a["email"]: a["counts"] for a in admin.get("/api/admin/stats").json()["accounts"]}
    assert counts["bob@example.com"]["items added"] == 2 and counts["alice@example.com"]["items added"] == 0
