-- CAIRN Private Per-User Hypotheses & Custom COA ACH Evaluations
-- Allows analysts to propose custom hypotheses/COAs, run immediate ACH analysis
-- against case evidence families, and persist results privately across sessions.

create table if not exists public.user_hypotheses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  case_id text not null check (char_length(btrim(case_id)) between 1 and 120),
  title text not null default '' check (char_length(title) <= 180),
  statement text not null check (char_length(btrim(statement)) between 15 and 1200),
  scope_type text not null default 'alternative'
    check (scope_type in ('alternative', 'standalone')),
  countries text[] not null default '{}',
  keywords text[] not null default '{}',
  ach_evaluations jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists user_hypotheses_user_case_idx
  on public.user_hypotheses (user_id, case_id);

drop trigger if exists trg_user_hypotheses_updated_at on public.user_hypotheses;
create trigger trg_user_hypotheses_updated_at
  before update on public.user_hypotheses
  for each row execute function public.cairn_set_updated_at();

revoke all on table public.user_hypotheses from public, anon;
grant select, insert, update, delete on table public.user_hypotheses to authenticated;

alter table public.user_hypotheses enable row level security;

create policy user_hypotheses_select_own on public.user_hypotheses
  for select to authenticated
  using ((select auth.uid()) = user_id);

create policy user_hypotheses_insert_own on public.user_hypotheses
  for insert to authenticated
  with check ((select auth.uid()) = user_id);

create policy user_hypotheses_update_own on public.user_hypotheses
  for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy user_hypotheses_delete_own on public.user_hypotheses
  for delete to authenticated
  using ((select auth.uid()) = user_id);
