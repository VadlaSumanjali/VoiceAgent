"""Real PostgreSQL migration, trigger, constraint, and Row Level Security (RLS) tests.

Applies migrations 001, 002, and 003 against a real PostgreSQL instance with
Supabase-compatible `auth.users`, `auth.uid()`, `anon`, and `authenticated` roles.

Verifies:
- Migration ordering, legacy data preservation, triggers, composite task/event links,
  and safe re-application of 002 & 003.
- Bidirectional User A <-> User B RLS isolation across user-owned tables.
- Spoofed user_id inserts, cross-user task/event links, cross-user message inserts,
  unauthorized updates/deletes, audit_log immutability, and anon privilege denial.

Set TEST_DATABASE_URL (e.g. postgresql://postgres@127.0.0.1:55432/voxa_test) to run
against a live PostgreSQL instance. Never run against production.
"""

import os
from pathlib import Path
import time
import pytest


MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "supabase" / "migrations"
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


def _connect_live_postgres():
    if not TEST_DATABASE_URL:
        pytest.skip(
            "BLOCKED: TEST_DATABASE_URL is not configured for live PostgreSQL RLS verification."
        )
    try:
        import psycopg  # type: ignore
    except ImportError:
        pytest.skip(
            "BLOCKED: psycopg is not installed in backend/.venv for direct PostgreSQL RLS tests."
        )
    return psycopg.connect(TEST_DATABASE_URL, autocommit=False)


def _bootstrap_supabase_auth_shim(cur) -> None:
    cur.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                CREATE ROLE anon NOLOGIN;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                CREATE ROLE authenticated NOLOGIN;
            END IF;
        END $$;

        CREATE SCHEMA IF NOT EXISTS auth;

        CREATE TABLE IF NOT EXISTS auth.users (
            id UUID PRIMARY KEY,
            email TEXT UNIQUE,
            raw_user_meta_data JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE OR REPLACE FUNCTION auth.uid()
        RETURNS UUID
        LANGUAGE SQL
        STABLE
        AS $$
            SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid;
        $$;
        """
    )


def _as_user(cur, user_id: str) -> None:
    cur.execute("SET LOCAL ROLE authenticated;")
    cur.execute("SELECT set_config('request.jwt.claim.sub', %s, true);", (user_id,))


def _as_anon(cur) -> None:
    cur.execute("SET LOCAL ROLE anon;")
    cur.execute("SELECT set_config('request.jwt.claim.sub', '', true);")


@pytest.fixture()
def pg_rls_conn():
    conn = _connect_live_postgres()
    try:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")
            cur.execute("GRANT USAGE, CREATE ON SCHEMA public TO postgres;")
            _bootstrap_supabase_auth_shim(cur)
            cur.execute(
                (MIGRATIONS_DIR / "001_initial_schema.sql").read_text(encoding="utf-8")
            )
            # Insert pre-002 legacy record to verify preservation & profile backfill
            cur.execute("DELETE FROM auth.users WHERE id IN (%s::uuid, %s::uuid);", (USER_A, USER_B))
            cur.execute(
                """
                INSERT INTO auth.users (id, email, raw_user_meta_data)
                VALUES (%s::uuid, 'usera@example.com', '{"display_name":"User A"}'::jsonb);
                """,
                (USER_A,),
            )
            cur.execute(
                """
                INSERT INTO public.users (id, email, full_name)
                VALUES (%s::uuid, 'usera@example.com', 'User A Legacy Name');
                """,
                (USER_A,),
            )
            cur.execute(
                """
                INSERT INTO public.tasks (id, user_id, title)
                VALUES ('00000000-0000-4000-8000-000000000001'::uuid, %s::uuid, 'Pre-002 Task');
                """,
                (USER_A,),
            )

            # Apply Stage 1 migrations cleanly in sequence
            for name in (
                "002_stage1_multitenant_foundation.sql",
                "003_stage1_rls_and_grants.sql",
            ):
                cur.execute((MIGRATIONS_DIR / name).read_text(encoding="utf-8"))

            # Re-apply 002 & 003 to confirm safe idempotent reapplication
            for name in (
                "002_stage1_multitenant_foundation.sql",
                "003_stage1_rls_and_grants.sql",
            ):
                cur.execute((MIGRATIONS_DIR / name).read_text(encoding="utf-8"))

            # Insert User B AFTER 002+003 so handle_new_auth_user trigger provisions profile/settings/voice_prefs
            cur.execute(
                """
                INSERT INTO auth.users (id, email, raw_user_meta_data)
                VALUES (%s::uuid, 'userb@example.com', '{"display_name":"User B"}'::jsonb);
                """,
                (USER_B,),
            )
        conn.commit()
        yield conn
    finally:
        conn.rollback()
        conn.close()


def test_migrations_triggers_links_and_data_preservation(pg_rls_conn) -> None:
    # Verify legacy User A data survived & backfilled into public.profiles
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        cur.execute("SELECT display_name FROM public.profiles WHERE id = %s::uuid;", (USER_A,))
        assert cur.fetchone() == ("User A Legacy Name",)
        cur.execute("SELECT title FROM public.tasks WHERE user_id = %s::uuid;", (USER_A,))
        assert cur.fetchone() == ("Pre-002 Task",)
    pg_rls_conn.commit()

    # Verify signup trigger provisioned User B profile, settings, and voice preferences
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_B)
        cur.execute("SELECT display_name FROM public.profiles WHERE id = %s::uuid;", (USER_B,))
        assert cur.fetchone() == ("User B",)
        cur.execute("SELECT timezone FROM public.user_settings WHERE user_id = %s::uuid;", (USER_B,))
        assert cur.fetchone() == ("Asia/Kolkata",)
        cur.execute("SELECT wake_phrase FROM public.voice_preferences WHERE user_id = %s::uuid;", (USER_B,))
        assert cur.fetchone() == ("Hey Voxa",)
    pg_rls_conn.commit()

    # Verify same-user bilateral task <-> event link + updated_at trigger + pre-delete unlink trigger
    task_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa9"
    event_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb9"
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        cur.execute(
            """
            INSERT INTO public.calendar_events (id, user_id, title, start_time, end_time)
            VALUES (%s::uuid, %s::uuid, 'Linked Study', NOW() + interval '1 hour', NOW() + interval '2 hour');
            """,
            (event_id, USER_A),
        )
        cur.execute(
            """
            INSERT INTO public.tasks (id, user_id, title, due_time, linked_event_id)
            VALUES (%s::uuid, %s::uuid, 'Study Linked Task', '19:00', %s::uuid)
            RETURNING updated_at;
            """,
            (task_id, USER_A, event_id),
        )
        t_created_upd = cur.fetchone()[0]
        cur.execute(
            "UPDATE public.calendar_events SET linked_task_id = %s::uuid WHERE id = %s::uuid;",
            (task_id, event_id),
        )
    pg_rls_conn.commit()

    time.sleep(0.02)
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        cur.execute(
            "UPDATE public.tasks SET title = 'Updated Linked Task' WHERE id = %s::uuid RETURNING updated_at;",
            (task_id,),
        )
        assert cur.fetchone()[0] > t_created_upd
        # Delete event -> unlink trigger clears linked_event_id cleanly on task
        cur.execute("DELETE FROM public.calendar_events WHERE id = %s::uuid;", (event_id,))
        cur.execute("SELECT linked_event_id FROM public.tasks WHERE id = %s::uuid;", (task_id,))
        assert cur.fetchone() == (None,)
    pg_rls_conn.commit()


def test_rls_bidirectional_user_isolation_and_anon_rejection(pg_rls_conn) -> None:
    import psycopg

    task_a_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"
    task_b_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1"
    event_b_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2"
    conv_a_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa3"
    conv_b_id = "cccccccc-cccc-4ccc-8ccc-ccccccccccc3"

    # Seed User B records cleanly and commit
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_B)
        cur.execute(
            "INSERT INTO public.tasks (id, user_id, title) VALUES (%s::uuid, %s::uuid, 'User B Private Task');",
            (task_b_id, USER_B),
        )
        cur.execute(
            """
            INSERT INTO public.calendar_events (id, user_id, title, start_time, end_time)
            VALUES (%s::uuid, %s::uuid, 'User B Private Meeting', NOW() + interval '1 hour', NOW() + interval '2 hour');
            """,
            (event_b_id, USER_B),
        )
        cur.execute(
            "INSERT INTO public.conversations (id, user_id, title) VALUES (%s::uuid, %s::uuid, 'User B Private Chat');",
            (conv_b_id, USER_B),
        )
        cur.execute(
            """
            INSERT INTO public.messages (conversation_id, user_id, role, content)
            VALUES (%s::uuid, %s::uuid, 'user', 'Secret message B');
            """,
            (conv_b_id, USER_B),
        )
        cur.execute(
            """
            INSERT INTO public.audit_logs (user_id, action, resource_type, resource_id)
            VALUES (%s::uuid, 'task.create', 'task', %s);
            """,
            (USER_B, task_b_id),
        )
    pg_rls_conn.commit()

    # Seed User A records cleanly and commit BEFORE testing negative assertions
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        cur.execute(
            "INSERT INTO public.tasks (id, user_id, title) VALUES (%s::uuid, %s::uuid, 'User A Own Task');",
            (task_a_id, USER_A),
        )
        cur.execute(
            "INSERT INTO public.conversations (id, user_id, title) VALUES (%s::uuid, %s::uuid, 'User A Chat');",
            (conv_a_id, USER_A),
        )
        cur.execute(
            """
            INSERT INTO public.messages (conversation_id, user_id, role, content)
            VALUES (%s::uuid, %s::uuid, 'user', 'Hello A');
            """,
            (conv_a_id, USER_A),
        )
    pg_rls_conn.commit()

    # 1. Verify User A reads ONLY User A records
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        cur.execute("SELECT id::text FROM public.tasks ORDER BY title;")
        a_tasks = {r[0] for r in cur.fetchall()}
        assert task_a_id in a_tasks and task_b_id not in a_tasks
        cur.execute("SELECT id::text FROM public.calendar_events;")
        assert cur.fetchall() == []
        cur.execute("SELECT id::text FROM public.conversations;")
        assert [r[0] for r in cur.fetchall()] == [conv_a_id]
        cur.execute("SELECT content FROM public.messages;")
        assert [r[0] for r in cur.fetchall()] == ["Hello A"]
        cur.execute("SELECT id::text FROM public.profiles;")
        assert [r[0] for r in cur.fetchall()] == [USER_A]
        cur.execute("SELECT id::text FROM public.audit_logs;")
        assert cur.fetchall() == []
    pg_rls_conn.commit()

    # 2. Verify User B reads ONLY User B records
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_B)
        cur.execute("SELECT id::text FROM public.tasks;")
        assert [r[0] for r in cur.fetchall()] == [task_b_id]
        cur.execute("SELECT id::text FROM public.calendar_events;")
        assert [r[0] for r in cur.fetchall()] == [event_b_id]
        cur.execute("SELECT id::text FROM public.conversations;")
        assert [r[0] for r in cur.fetchall()] == [conv_b_id]
        cur.execute("SELECT content FROM public.messages;")
        assert [r[0] for r in cur.fetchall()] == ["Secret message B"]
        cur.execute("SELECT id::text FROM public.profiles;")
        assert [r[0] for r in cur.fetchall()] == [USER_B]
    pg_rls_conn.commit()

    # 3. Spoofed user_id inserts must fail RLS WITH CHECK
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        with pytest.raises(psycopg.Error):
            cur.execute(
                "INSERT INTO public.tasks (user_id, title) VALUES (%s::uuid, 'Spoofed');",
                (USER_B,),
            )
        pg_rls_conn.rollback()

    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_B)
        with pytest.raises(psycopg.Error):
            cur.execute(
                "INSERT INTO public.tasks (user_id, title) VALUES (%s::uuid, 'Spoofed B->A');",
                (USER_A,),
            )
        pg_rls_conn.rollback()

    # 4. Cross-user conversation message insertion must fail
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        with pytest.raises(psycopg.Error):
            cur.execute(
                """
                INSERT INTO public.messages (conversation_id, user_id, role, content)
                VALUES (%s::uuid, %s::uuid, 'user', 'Cross-user injection');
                """,
                (conv_b_id, USER_A),
            )
        pg_rls_conn.rollback()

    # 5. Cross-user task -> event link must fail FK integrity (at commit / constraint check)
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_A)
        cur.execute(
            "UPDATE public.tasks SET linked_event_id = %s::uuid WHERE id = %s::uuid;",
            (event_b_id, task_a_id),
        )
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            pg_rls_conn.commit()
        pg_rls_conn.rollback()

    # 6. Unauthorized updates and deletes affect 0 rows; audit_log updates/deletes fail privilege check
    with pg_rls_conn.cursor() as cur:
        _as_user(cur, USER_B)
        cur.execute("UPDATE public.tasks SET title = 'Tampered' WHERE id = %s::uuid;", (task_a_id,))
        assert cur.rowcount == 0
        cur.execute("DELETE FROM public.tasks WHERE id = %s::uuid;", (task_a_id,))
        assert cur.rowcount == 0
        cur.execute("UPDATE public.conversations SET title = 'Tampered' WHERE id = %s::uuid;", (conv_a_id,))
        assert cur.rowcount == 0
        cur.execute("DELETE FROM public.conversations WHERE id = %s::uuid;", (conv_a_id,))
        assert cur.rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute("UPDATE public.audit_logs SET action = 'tamper';")
        pg_rls_conn.rollback()

    # 7. Anonymous role cannot read or write private tables
    with pg_rls_conn.cursor() as cur:
        _as_anon(cur)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute("SELECT id FROM public.tasks;")
        pg_rls_conn.rollback()

    with pg_rls_conn.cursor() as cur:
        _as_anon(cur)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute("SELECT id FROM public.profiles;")
        pg_rls_conn.rollback()
