-- Voxa — Stage 1 Row Level Security (RLS) & Least-Privilege Grants

-- 1. Ensure RLS is enabled on all Stage 1 and legacy user-owned tables
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.calendar_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.habits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.habit_completions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workouts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.meals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.water_intake ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.voice_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.connected_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.idempotency_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

-- 2. Revoke default PUBLIC / anon access to private user tables
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        GRANT USAGE ON SCHEMA public TO authenticated;
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            public.users,
            public.profiles,
            public.user_settings,
            public.tasks,
            public.calendar_events,
            public.habits,
            public.habit_completions,
            public.workouts,
            public.meals,
            public.water_intake,
            public.notifications,
            public.conversations,
            public.messages,
            public.voice_preferences,
            public.integrations,
            public.connected_accounts,
            public.approval_requests,
            public.email_messages,
            public.idempotency_records
        TO authenticated;
        -- Audit logs are append-only for authenticated users (no UPDATE or DELETE)
        REVOKE ALL ON public.audit_logs FROM authenticated;
        GRANT SELECT, INSERT ON public.audit_logs TO authenticated;
    END IF;
END $$;

-- 3. Drop legacy blanket policies before applying explicit SELECT/INSERT/UPDATE/DELETE policies
DROP POLICY IF EXISTS users_own ON public.users;
DROP POLICY IF EXISTS tasks_own ON public.tasks;
DROP POLICY IF EXISTS calendar_own ON public.calendar_events;
DROP POLICY IF EXISTS habits_own ON public.habits;
DROP POLICY IF EXISTS habit_completions_own ON public.habit_completions;
DROP POLICY IF EXISTS workouts_own ON public.workouts;
DROP POLICY IF EXISTS meals_own ON public.meals;
DROP POLICY IF EXISTS water_own ON public.water_intake;
DROP POLICY IF EXISTS notifications_own ON public.notifications;
DROP POLICY IF EXISTS conversations_own ON public.conversations;
DROP POLICY IF EXISTS messages_own ON public.messages;
DROP POLICY IF EXISTS settings_own ON public.user_settings;
DROP POLICY IF EXISTS connected_accounts_own ON public.connected_accounts;
DROP POLICY IF EXISTS approvals_own ON public.approval_requests;
DROP POLICY IF EXISTS email_messages_own ON public.email_messages;

-- 4. Profiles (owner column = id)
DROP POLICY IF EXISTS profiles_select_own ON public.profiles;
DROP POLICY IF EXISTS profiles_insert_own ON public.profiles;
DROP POLICY IF EXISTS profiles_update_own ON public.profiles;
DROP POLICY IF EXISTS profiles_delete_own ON public.profiles;

CREATE POLICY profiles_select_own ON public.profiles FOR SELECT TO authenticated USING (auth.uid() = id);
CREATE POLICY profiles_insert_own ON public.profiles FOR INSERT TO authenticated WITH CHECK (auth.uid() = id);
CREATE POLICY profiles_update_own ON public.profiles FOR UPDATE TO authenticated USING (auth.uid() = id) WITH CHECK (auth.uid() = id);
CREATE POLICY profiles_delete_own ON public.profiles FOR DELETE TO authenticated USING (auth.uid() = id);

-- 5. Legacy users compatibility table (owner column = id)
DROP POLICY IF EXISTS users_select_own ON public.users;
DROP POLICY IF EXISTS users_insert_own ON public.users;
DROP POLICY IF EXISTS users_update_own ON public.users;
DROP POLICY IF EXISTS users_delete_own ON public.users;

CREATE POLICY users_select_own ON public.users FOR SELECT TO authenticated USING (auth.uid() = id);
CREATE POLICY users_insert_own ON public.users FOR INSERT TO authenticated WITH CHECK (auth.uid() = id);
CREATE POLICY users_update_own ON public.users FOR UPDATE TO authenticated USING (auth.uid() = id) WITH CHECK (auth.uid() = id);
CREATE POLICY users_delete_own ON public.users FOR DELETE TO authenticated USING (auth.uid() = id);

-- 6. Standard user-owned tables: explicit SELECT / INSERT / UPDATE / DELETE policies
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'user_settings',
        'tasks',
        'calendar_events',
        'habits',
        'habit_completions',
        'workouts',
        'meals',
        'water_intake',
        'notifications',
        'conversations',
        'messages',
        'voice_preferences',
        'integrations',
        'connected_accounts',
        'approval_requests',
        'email_messages',
        'idempotency_records'
    ]
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS %I_select_own ON public.%I;', tbl, tbl);
        EXECUTE format('DROP POLICY IF EXISTS %I_insert_own ON public.%I;', tbl, tbl);
        EXECUTE format('DROP POLICY IF EXISTS %I_update_own ON public.%I;', tbl, tbl);
        EXECUTE format('DROP POLICY IF EXISTS %I_delete_own ON public.%I;', tbl, tbl);

        EXECUTE format(
            'CREATE POLICY %I_select_own ON public.%I FOR SELECT TO authenticated USING (auth.uid() = user_id);',
            tbl, tbl
        );
        EXECUTE format(
            'CREATE POLICY %I_insert_own ON public.%I FOR INSERT TO authenticated WITH CHECK (auth.uid() = user_id);',
            tbl, tbl
        );
        EXECUTE format(
            'CREATE POLICY %I_update_own ON public.%I FOR UPDATE TO authenticated USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);',
            tbl, tbl
        );
        EXECUTE format(
            'CREATE POLICY %I_delete_own ON public.%I FOR DELETE TO authenticated USING (auth.uid() = user_id);',
            tbl, tbl
        );
    END LOOP;
END $$;

-- 7. Audit logs (SELECT and INSERT scoped to owner; updates/deletes denied)
DROP POLICY IF EXISTS audit_logs_select_own ON public.audit_logs;
DROP POLICY IF EXISTS audit_logs_insert_own ON public.audit_logs;

CREATE POLICY audit_logs_select_own ON public.audit_logs
    FOR SELECT TO authenticated USING (auth.uid() = user_id);
CREATE POLICY audit_logs_insert_own ON public.audit_logs
    FOR INSERT TO authenticated WITH CHECK (auth.uid() = user_id);
