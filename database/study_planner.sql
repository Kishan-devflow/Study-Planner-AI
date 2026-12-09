-- Run in Supabase Dashboard > SQL Editor after the existing Supabase setup.
-- Each saved plan is private to the authenticated account that created it.
begin;

create table if not exists public.study_plans (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  exam_date date not null,
  subjects jsonb not null check (jsonb_typeof(subjects) = 'array'),
  schedule jsonb not null check (jsonb_typeof(schedule) = 'array'),
  ai_generated boolean not null default false,
  created_at timestamptz not null default now()
);

create index if not exists study_plans_user_created_idx
  on public.study_plans (user_id, created_at desc);

alter table public.study_plans enable row level security;

drop policy if exists "students read own study plans" on public.study_plans;
create policy "students read own study plans"
  on public.study_plans for select to authenticated
  using (user_id = (select auth.uid()));

drop policy if exists "students save own study plans" on public.study_plans;
create policy "students save own study plans"
  on public.study_plans for insert to authenticated
  with check (user_id = (select auth.uid()));

drop policy if exists "students delete own study plans" on public.study_plans;
create policy "students delete own study plans"
  on public.study_plans for delete to authenticated
  using (user_id = (select auth.uid()));

grant select, insert, delete on public.study_plans to authenticated;

commit;
