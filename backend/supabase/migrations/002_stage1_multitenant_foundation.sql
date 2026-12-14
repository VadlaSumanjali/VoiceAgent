-- Voxa — Stage 1 Cloud Foundation & Multi-Tenant Schema Migration
-- Preserves 001_initial_schema.sql compatibility via additive ALTER TABLE and safe evolution.

-- 0. Shared trigger functions
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- 1. Profiles (canonical user profile keyed by auth.users.id)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    display_name TEXT NOT NULL DEFAULT '',
    avatar_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Preserve any existing public.users records in public.profiles
INSERT INTO public.profiles (id, display_name, created_at, updated_at)
SELECT u.id, COALESCE(u.full_name, ''), COALESCE(u.created_at, NOW()), COALESCE(u.updated_at, NOW())
FROM public.users u
ON CONFLICT (id) DO NOTHING;

-- Keep public.profiles, public.users, user_settings, and voice_preferences provisioned on signup
CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    meta_name TEXT;
BEGIN
    meta_name := COALESCE(
        NEW.raw_user_meta_data ->> 'display_name',
        NEW.raw_user_meta_data ->> 'full_name',
        ''
    );

    INSERT INTO public.users (id, email, full_name)
    VALUES (NEW.id, NEW.email, meta_name)
    ON CONFLICT (id) DO UPDATE SET
        email = COALESCE(EXCLUDED.email, public.users.email),
        updated_at = NOW();

    INSERT INTO public.profiles (id, display_name)
    VALUES (NEW.id, meta_name)
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO public.user_settings (user_id)
    VALUES (NEW.id)
    ON CONFLICT (user_id) DO NOTHING;

    INSERT INTO public.voice_preferences (user_id)
    VALUES (NEW.id)
    ON CONFLICT (user_id) DO NOTHING;

    RETURN NEW;
END;
$$;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth')
       AND EXISTS (
           SELECT 1 FROM information_schema.tables
           WHERE table_schema = 'auth' AND table_name = 'users'
       )
    THEN
        DROP TRIGGER IF EXISTS on_auth_user_created_voxa ON auth.users;
        CREATE TRIGGER on_auth_user_created_voxa
            AFTER INSERT ON auth.users
            FOR EACH ROW
            EXECUTE FUNCTION public.handle_new_auth_user();
    END IF;
END $$;

-- 2. User Settings evolution
ALTER TABLE public.user_settings
    ADD COLUMN IF NOT EXISTS timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    ADD COLUMN IF NOT EXISTS preferred_language TEXT NOT NULL DEFAULT 'en',
    ADD COLUMN IF NOT EXISTS voice_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS wake_word_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS wake_phrase TEXT NOT NULL DEFAULT 'Hey Voxa',
    ADD COLUMN IF NOT EXISTS theme TEXT NOT NULL DEFAULT 'light' CHECK (theme IN ('light', 'dark'));

-- 3. Tasks & Calendar Events evolution + same-user bilateral linking
ALTER TABLE public.tasks
    ADD COLUMN IF NOT EXISTS due_time TEXT,
    ADD COLUMN IF NOT EXISTS linked_event_id UUID;

ALTER TABLE public.calendar_events
    ADD COLUMN IF NOT EXISTS timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    ADD COLUMN IF NOT EXISTS linked_task_id UUID;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_tasks_id_user'
    ) THEN
        ALTER TABLE public.tasks ADD CONSTRAINT uq_tasks_id_user UNIQUE (id, user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_calendar_events_id_user'
    ) THEN
        ALTER TABLE public.calendar_events ADD CONSTRAINT uq_calendar_events_id_user UNIQUE (id, user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_tasks_linked_event_same_user'
    ) THEN
        ALTER TABLE public.tasks
            ADD CONSTRAINT fk_tasks_linked_event_same_user
            FOREIGN KEY (linked_event_id, user_id)
            REFERENCES public.calendar_events(id, user_id)
            DEFERRABLE INITIALLY DEFERRED;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_calendar_events_linked_task_same_user'
    ) THEN
        ALTER TABLE public.calendar_events
            ADD CONSTRAINT fk_calendar_events_linked_task_same_user
            FOREIGN KEY (linked_task_id, user_id)
            REFERENCES public.tasks(id, user_id)
            DEFERRABLE INITIALLY DEFERRED;
    END IF;
END $$;

-- Safely unlink bilateral references before deleting either record
CREATE OR REPLACE FUNCTION public.unlink_calendar_event_references()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE public.tasks
    SET linked_event_id = NULL, updated_at = NOW()
    WHERE linked_event_id = OLD.id AND user_id = OLD.user_id;
    RETURN OLD;
END;
$$;

CREATE OR REPLACE FUNCTION public.unlink_task_references()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE public.calendar_events
    SET linked_task_id = NULL, updated_at = NOW()
    WHERE linked_task_id = OLD.id AND user_id = OLD.user_id;
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS trg_calendar_events_unlink_task ON public.calendar_events;
CREATE TRIGGER trg_calendar_events_unlink_task
    BEFORE DELETE ON public.calendar_events
    FOR EACH ROW
    EXECUTE FUNCTION public.unlink_calendar_event_references();

DROP TRIGGER IF EXISTS trg_tasks_unlink_event ON public.tasks;
CREATE TRIGGER trg_tasks_unlink_event
    BEFORE DELETE ON public.tasks
    FOR EACH ROW
    EXECUTE FUNCTION public.unlink_task_references();

CREATE INDEX IF NOT EXISTS idx_tasks_user_linked_event ON public.tasks(user_id, linked_event_id) WHERE linked_event_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_calendar_user_linked_task ON public.calendar_events(user_id, linked_task_id) WHERE linked_task_id IS NOT NULL;

-- 4. Conversations & Messages ownership integrity
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_conversations_id_user'
    ) THEN
        ALTER TABLE public.conversations ADD CONSTRAINT uq_conversations_id_user UNIQUE (id, user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_messages_conversation_same_user'
    ) THEN
        ALTER TABLE public.messages
            ADD CONSTRAINT fk_messages_conversation_same_user
            FOREIGN KEY (conversation_id, user_id)
            REFERENCES public.conversations(id, user_id)
            ON DELETE CASCADE;
    END IF;
END $$;

ALTER TABLE public.messages
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_conversations_user_updated ON public.conversations(user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_messages_user_conv_created ON public.messages(user_id, conversation_id, created_at);

-- 5. Voice Preferences (never stores continuous raw audio)
CREATE TABLE IF NOT EXISTS public.voice_preferences (
    user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    wake_word_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    wake_word_sensitivity DOUBLE PRECISION NOT NULL DEFAULT 0.5 CHECK (wake_word_sensitivity >= 0.0 AND wake_word_sensitivity <= 1.0),
    wake_phrase TEXT NOT NULL DEFAULT 'Hey Voxa',
    voice_response_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    tts_voice TEXT NOT NULL DEFAULT 'default',
    speech_preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
    audio_settings JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Integrations (clean evolution compatible with public.connected_accounts)
CREATE TABLE IF NOT EXISTS public.integrations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    account_identifier TEXT NOT NULL DEFAULT '',
    connection_status TEXT NOT NULL DEFAULT 'disconnected' CHECK (connection_status IN ('connected', 'disconnected', 'error', 'expired')),
    encrypted_credential_ref TEXT,
    scopes TEXT[] NOT NULL DEFAULT '{}',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, provider)
);

-- Copy non-secret metadata from legacy connected_accounts if present
INSERT INTO public.integrations (id, user_id, provider, account_identifier, connection_status, scopes, created_at, updated_at)
SELECT ca.id, ca.user_id, ca.provider, ca.account_identifier,
       CASE WHEN ca.status IN ('connected', 'disconnected', 'error', 'expired') THEN ca.status ELSE 'disconnected' END,
       COALESCE(ca.scopes, '{}'),
       COALESCE(ca.created_at, NOW()),
       COALESCE(ca.updated_at, NOW())
FROM public.connected_accounts ca
ON CONFLICT (user_id, provider) DO NOTHING;

CREATE INDEX IF NOT EXISTS idx_integrations_user_provider ON public.integrations(user_id, provider);

-- 7. Idempotency Records (user + operation scoped)
CREATE TABLE IF NOT EXISTS public.idempotency_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    idempotency_key TEXT NOT NULL,
    operation TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    result_reference JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    UNIQUE (user_id, operation, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_idempotency_user_expires ON public.idempotency_records(user_id, expires_at);

-- 8. Audit Logs (append-only security & action trace; never contains credentials)
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_user_created ON public.audit_logs(user_id, created_at DESC);

-- 9. Updated_at triggers
DROP TRIGGER IF EXISTS trg_profiles_updated_at ON public.profiles;
CREATE TRIGGER trg_profiles_updated_at BEFORE UPDATE ON public.profiles FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_user_settings_updated_at ON public.user_settings;
CREATE TRIGGER trg_user_settings_updated_at BEFORE UPDATE ON public.user_settings FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_tasks_updated_at ON public.tasks;
CREATE TRIGGER trg_tasks_updated_at BEFORE UPDATE ON public.tasks FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_calendar_events_updated_at ON public.calendar_events;
CREATE TRIGGER trg_calendar_events_updated_at BEFORE UPDATE ON public.calendar_events FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_conversations_updated_at ON public.conversations;
CREATE TRIGGER trg_conversations_updated_at BEFORE UPDATE ON public.conversations FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_voice_preferences_updated_at ON public.voice_preferences;
CREATE TRIGGER trg_voice_preferences_updated_at BEFORE UPDATE ON public.voice_preferences FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_integrations_updated_at ON public.integrations;
CREATE TRIGGER trg_integrations_updated_at BEFORE UPDATE ON public.integrations FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
