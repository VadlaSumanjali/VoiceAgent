"""Phase 2 API and business-logic tests across all modules."""

from datetime import date, datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _make_client() -> TestClient:
    settings = Settings(
        app_name="Personal AI Assistant Test",
        app_env="test",
        app_version="0.1.0",
    )
    return TestClient(create_app(settings))


def test_tasks_crud_filters_and_completion() -> None:
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    with _make_client() as client:
        r1 = client.post(
            "/api/tasks",
            json={
                "title": "Study Java",
                "priority": "high",
                "category": "learning",
                "due_date": today,
            },
        )
        assert r1.status_code == 201
        t1 = r1.json()

        r2 = client.post(
            "/api/tasks",
            json={"title": "Overdue Report", "priority": "urgent", "due_date": yesterday},
        )
        assert r2.status_code == 201
        t2 = r2.json()

        today_res = client.get("/api/tasks?view=today")
        assert today_res.status_code == 200
        assert [t["id"] for t in today_res.json()["items"]] == [t1["id"]]

        overdue_res = client.get("/api/tasks?view=overdue")
        assert [t["id"] for t in overdue_res.json()["items"]] == [t2["id"]]

        comp_res = client.post(f"/api/tasks/{t1['id']}/complete")
        assert comp_res.status_code == 200
        assert comp_res.json()["status"] == "completed"
        assert comp_res.json()["completed_at"] is not None

        del_res = client.delete(f"/api/tasks/{t2['id']}")
        assert del_res.status_code == 204
        assert client.get(f"/api/tasks/{t2['id']}").status_code == 404


def test_calendar_crud_and_conflict_detection() -> None:
    base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(days=1)
    with _make_client() as client:
        ev1 = client.post(
            "/api/calendar/events",
            json={
                "title": "Architecture Review",
                "start_time": base.isoformat(),
                "end_time": (base + timedelta(hours=1)).isoformat(),
            },
        )
        assert ev1.status_code == 201
        assert ev1.json()["conflicts"] == []

        ev2 = client.post(
            "/api/calendar/events",
            json={
                "title": "Overlapping Sync",
                "start_time": (base + timedelta(minutes=30)).isoformat(),
                "end_time": (base + timedelta(minutes=90)).isoformat(),
            },
        )
        assert ev2.status_code == 201
        assert len(ev2.json()["conflicts"]) == 1
        assert ev2.json()["conflicts"][0]["title"] == "Architecture Review"

        bad = client.post(
            "/api/calendar/events",
            json={
                "title": "Invalid Time Range",
                "start_time": (base + timedelta(hours=2)).isoformat(),
                "end_time": base.isoformat(),
            },
        )
        assert bad.status_code == 422


def test_habits_and_streak_calculation() -> None:
    today = date.today()
    yesterday = today - timedelta(days=1)
    with _make_client() as client:
        res = client.post(
            "/api/habits",
            json={"title": "Practice DSA", "frequency": "daily", "target_per_week": 7},
        )
        assert res.status_code == 201
        habit_id = res.json()["id"]

        c1 = client.post(
            f"/api/habits/{habit_id}/complete",
            json={"completed_date": yesterday.isoformat()},
        )
        assert c1.status_code == 200
        assert c1.json()["current_streak"] == 1

        c2 = client.post(
            f"/api/habits/{habit_id}/complete",
            json={"completed_date": today.isoformat()},
        )
        assert c2.status_code == 200
        assert c2.json()["current_streak"] == 2
        assert c2.json()["longest_streak"] == 2
        assert c2.json()["completed_today"] is True


def test_fitness_and_nutrition_workflows() -> None:
    today = date.today().isoformat()
    with _make_client() as client:
        w = client.post(
            "/api/fitness/workouts",
            json={
                "title": "Upper Body",
                "workout_type": "strength",
                "scheduled_date": today,
                "duration_minutes": 45,
                "status": "completed",
            },
        )
        assert w.status_code == 201
        wid = w.json()["id"]

        ex = client.post(
            f"/api/fitness/workouts/{wid}/exercises",
            json={"name": "Bench Press", "sets": 4, "reps": 8, "weight_kg": 60},
        )
        assert ex.status_code == 200
        assert len(ex.json()["exercises"]) == 1

        fit = client.get("/api/fitness").json()
        assert fit["summary"]["active_minutes_today"] == 45

        m1 = client.post(
            "/api/nutrition/meals",
            json={"name": "Oatmeal", "meal_type": "breakfast", "calories": 350, "is_estimated": False},
        )
        m2 = client.post(
            "/api/nutrition/meals",
            json={"name": "Cafe Wrap", "meal_type": "lunch", "calories": 550, "is_estimated": True},
        )
        w1 = client.post("/api/nutrition/water", json={"amount_ml": 500})
        assert m1.status_code == 201 and m2.status_code == 201 and w1.status_code == 201

        nut = client.get("/api/nutrition").json()
        assert nut["totals"]["calories"] == 900
        assert nut["totals"]["water_ml"] == 500
        assert nut["totals"]["estimated_meals_count"] == 1
        assert nut["totals"]["user_entered_meals_count"] == 1


def test_email_approval_gate_and_notifications() -> None:
    with _make_client() as client:
        draft = client.post(
            "/api/email/drafts",
            json={
                "recipient": "manager@example.com",
                "subject": "Weekly Update",
                "body": "Completed Phase 1 and started Phase 2.",
            },
        ).json()

        # Sending without approval_id must return approval_required (backend-enforced)
        send_res = client.post("/api/email/send", json={"draft_id": draft["id"]})
        assert send_res.status_code == 200
        assert send_res.json()["status"] == "approval_required"
        approval_id = send_res.json()["approval_request"]["id"]

        # Approve, then attempt send -> blocked honestly because Gmail OAuth is not configured yet
        dec = client.post(
            f"/api/approvals/{approval_id}/decide",
            json={"decision": "approve"},
        )
        assert dec.status_code == 200
        assert dec.json()["status"] == "approved"

        exec_res = client.post(
            "/api/email/send",
            json={"draft_id": draft["id"], "approval_id": approval_id},
        )
        assert exec_res.status_code == 503

        # Notification channels: in_app delivers, whatsapp fails honestly until configured
        n_inapp = client.post(
            "/api/notifications",
            json={"title": "Task Reminder", "message": "Study Java", "channel": "in_app"},
        )
        assert n_inapp.status_code == 201
        assert n_inapp.json()["status"] == "delivered"

        n_wa = client.post(
            "/api/notifications",
            json={"title": "WA Alert", "message": "Test", "channel": "whatsapp"},
        )
        assert n_wa.status_code == 201
        assert n_wa.json()["status"] == "failed"

        dash = client.get("/api/dashboard/summary")
        assert dash.status_code == 200
        assert dash.json()["notifications"]["unread_count"] == 2
