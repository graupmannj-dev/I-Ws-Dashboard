-- Grant service_role read/write table privileges for GitHub Actions automation
-- while preserving strict RLS and zero anon access.
GRANT SELECT, INSERT, UPDATE, DELETE ON public.lead_time_examples TO service_role;
GRANT SELECT ON public.admin_users TO service_role;
GRANT SELECT ON public.user_profiles TO service_role;
GRANT SELECT ON public.user_aors TO service_role;
GRANT SELECT ON public.user_hypotheses TO service_role;
