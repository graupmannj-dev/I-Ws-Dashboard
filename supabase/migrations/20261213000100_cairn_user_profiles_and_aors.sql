-- CAIRN User Profiles, Custom AORs & Cross-Device Workspace Persistence
-- Strictly enforces tenant isolation via Postgres Row-Level Security (RLS).

create or replace function public.cairn_set_updated_at()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create table if not exists public.user_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default '',
  email text not null default '',
  weekly_rollup boolean not null default true,
  alerts_enabled boolean not null default true,
  regions text[] not null default '{}',
  topics text[] not null default '{}',
  threshold numeric(4,2) not null default 1.50
    check (threshold >= 0.05 and threshold <= 10.00),
  ach_weights jsonb not null default '{}'::jsonb,
  active_aor_id uuid null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.user_aors (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null check (char_length(btrim(name)) between 1 and 80),
  description text not null default '' check (char_length(description) <= 400),
  countries text[] not null default '{}',
  keywords text[] not null default '{}',
  source_modes text[] not null default '{}',
  bbox jsonb null,
  min_severity text not null default 'all'
    check (min_severity in ('all', 'watch', 'high', 'active', 'critical')),
  alert_enabled boolean not null default true,
  alert_threshold numeric(4,2) not null default 1.50
    check (alert_threshold >= 0.05 and alert_threshold <= 10.00),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.user_profiles
  drop constraint if exists user_profiles_active_aor_id_fkey;

alter table public.user_profiles
  add constraint user_profiles_active_aor_id_fkey
  foreign key (active_aor_id) references public.user_aors(id) on delete set null;

create index if not exists user_aors_user_id_idx on public.user_aors (user_id);
create index if not exists user_profiles_active_aor_id_idx on public.user_profiles (active_aor_id);

drop trigger if exists trg_user_profiles_updated_at on public.user_profiles;
create trigger trg_user_profiles_updated_at
  before update on public.user_profiles
  for each row execute function public.cairn_set_updated_at();

drop trigger if exists trg_user_aors_updated_at on public.user_aors;
create trigger trg_user_aors_updated_at
  before update on public.user_aors
  for each row execute function public.cairn_set_updated_at();

-- Explicit least-privilege grants (zero anon access to user tables)
grant usage on schema public to authenticated;
revoke all on table public.user_profiles from public, anon;
revoke all on table public.user_aors from public, anon;
grant select, insert, update, delete on table public.user_profiles to authenticated;
grant select, insert, update, delete on table public.user_aors to authenticated;

alter table public.user_profiles enable row level security;
alter table public.user_aors enable row level security;

-- user_profiles RLS policies
create policy user_profiles_select_own on public.user_profiles
  for select to authenticated
  using ((select auth.uid()) = user_id);

create policy user_profiles_insert_own on public.user_profiles
  for insert to authenticated
  with check ((select auth.uid()) = user_id);

create policy user_profiles_update_own on public.user_profiles
  for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy user_profiles_delete_own on public.user_profiles
  for delete to authenticated
  using ((select auth.uid()) = user_id);

-- user_aors RLS policies
create policy user_aors_select_own on public.user_aors
  for select to authenticated
  using ((select auth.uid()) = user_id);

create policy user_aors_insert_own on public.user_aors
  for insert to authenticated
  with check ((select auth.uid()) = user_id);

create policy user_aors_update_own on public.user_aors
  for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy user_aors_delete_own on public.user_aors
  for delete to authenticated
  using ((select auth.uid()) = user_id);
