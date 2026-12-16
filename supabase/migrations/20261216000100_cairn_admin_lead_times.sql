-- CAIRN Admin role + Private Lead-Time Examples Tracker (strictly admin RLS isolated)
CREATE TABLE IF NOT EXISTS public.admin_users (
  user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  username text NOT NULL UNIQUE,
  role text NOT NULL DEFAULT 'admin',
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.admin_users ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.admin_users FROM anon;
GRANT SELECT ON public.admin_users TO authenticated;

DROP POLICY IF EXISTS "admin_users_self_select" ON public.admin_users;
CREATE POLICY "admin_users_self_select"
  ON public.admin_users FOR SELECT TO authenticated
  USING ((select auth.uid()) = user_id);

CREATE OR REPLACE FUNCTION public.is_cairn_admin()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.admin_users WHERE user_id = (SELECT auth.uid())
  );
$$;

CREATE TABLE IF NOT EXISTS public.lead_time_examples (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  fingerprint text NOT NULL UNIQUE,
  title text NOT NULL,
  country text,
  topic text,
  status text NOT NULL DEFAULT 'pre_news_open'
    CHECK (status IN ('pre_news_open', 'confirmed_lead', 'strong_lead', 'historical_verified', 'false_positive')),
  first_detected_at timestamptz NOT NULL DEFAULT now(),
  mainstream_matched_at timestamptz,
  lead_hours numeric(8,1),
  alt_sources text[] NOT NULL DEFAULT '{}'::text[],
  gdelt_status text,
  gdelt_ratio numeric(8,2),
  evidence_urls jsonb NOT NULL DEFAULT '[]'::jsonb,
  summary text,
  analyst_notes text,
  created_by uuid REFERENCES auth.users(id) ON DELETE SET NULL DEFAULT auth.uid(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_lead_time_examples_status_detected
  ON public.lead_time_examples (status, first_detected_at DESC);

ALTER TABLE public.lead_time_examples ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.lead_time_examples FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.lead_time_examples TO authenticated;

DROP POLICY IF EXISTS "lead_times_admin_only" ON public.lead_time_examples;
CREATE POLICY "lead_times_admin_only"
  ON public.lead_time_examples FOR ALL TO authenticated
  USING (public.is_cairn_admin())
  WITH CHECK (public.is_cairn_admin());
