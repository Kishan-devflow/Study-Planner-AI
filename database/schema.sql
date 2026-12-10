-- EduPath AI Supabase setup. Run once in Supabase Dashboard > SQL Editor > New query.
-- Re-runnable: tables, catalog rows, and policies are idempotent.
begin;
create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated;
do $$ begin create type public.app_role as enum ('student','admin'); exception when duplicate_object then null; end $$;
do $$ begin create type public.task_status as enum ('pending','completed','skipped'); exception when duplicate_object then null; end $$;

create table if not exists public.profiles (
 id uuid primary key references auth.users(id) on delete cascade,
 full_name text not null default 'Student', email text, education_level text, course text,
 daily_study_minutes integer not null default 45 check(daily_study_minutes between 10 and 480),
 learning_goals text[] not null default '{}', role public.app_role not null default 'student', created_at timestamptz not null default now());
create table if not exists public.subjects (
 id uuid primary key default gen_random_uuid(), subject_name text not null unique, description text, created_at timestamptz not null default now());
create table if not exists public.topics (
 id uuid primary key default gen_random_uuid(), subject_id uuid not null references public.subjects(id) on delete cascade,
 topic_name text not null, description text, difficulty_level text, prerequisite_topic_id uuid references public.topics(id) on delete set null, unique(subject_id,topic_name));
create table if not exists public.questions (
 id uuid primary key default gen_random_uuid(), subject_id uuid not null references public.subjects(id) on delete cascade,
 topic_id uuid not null references public.topics(id) on delete cascade, question_text text not null,
 option_a text not null, option_b text not null, option_c text not null, option_d text not null,
 correct_answer char(1) not null check(correct_answer in ('A','B','C','D')), explanation text,
 difficulty_level text not null check(difficulty_level in ('beginner','intermediate','advanced')),
 constraint questions_subject_topic_text_unique unique(subject_id,topic_id,question_text));
do $$ begin
 if not exists(select 1 from pg_catalog.pg_constraint where conname='questions_subject_topic_text_unique' and conrelid='public.questions'::regclass) then
  alter table public.questions add constraint questions_subject_topic_text_unique unique(subject_id,topic_id,question_text);
 end if;
end $$;
create table if not exists public.assessments (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references public.profiles(id) on delete cascade,
 subject_id uuid not null references public.subjects(id), total_questions integer not null check(total_questions>=0),
 correct_answers integer not null default 0 check(correct_answers between 0 and total_questions),
 score_percentage numeric(5,2) not null default 0 check(score_percentage between 0 and 100), completed_at timestamptz, created_at timestamptz not null default now());
create table if not exists public.assessment_answers (
 id uuid primary key default gen_random_uuid(), assessment_id uuid not null references public.assessments(id) on delete cascade,
 question_id uuid not null references public.questions(id), selected_answer char(1) not null check(selected_answer in ('A','B','C','D')),
 is_correct boolean not null, unique(assessment_id,question_id));
create table if not exists public.assessment_questions (
 assessment_id uuid not null references public.assessments(id) on delete cascade,
 question_id uuid not null references public.questions(id) on delete cascade,
 primary key(assessment_id,question_id));
create table if not exists public.topic_performance (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references public.profiles(id) on delete cascade,
 topic_id uuid not null references public.topics(id) on delete cascade, total_attempts integer not null default 0 check(total_attempts>=0),
 correct_answers integer not null default 0 check(correct_answers between 0 and total_attempts),
 accuracy_percentage numeric(5,2) not null default 0 check(accuracy_percentage between 0 and 100), updated_at timestamptz not null default now(), unique(user_id,topic_id));
create table if not exists public.learning_paths (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references public.profiles(id) on delete cascade,
 subject_id uuid not null references public.subjects(id), title text not null, ai_analysis jsonb not null default '{}'::jsonb,
 status text not null default 'active', created_at timestamptz not null default now());
create table if not exists public.learning_tasks (
 id uuid primary key default gen_random_uuid(), learning_path_id uuid not null references public.learning_paths(id) on delete cascade,
 topic_id uuid references public.topics(id) on delete set null, task_title text not null, task_description text,
 estimated_minutes integer not null check(estimated_minutes between 1 and 480), scheduled_date date not null,
 status public.task_status not null default 'pending', completed_at timestamptz);
create table if not exists public.learning_resources (
 id uuid primary key default gen_random_uuid(), topic_id uuid not null references public.topics(id) on delete cascade,
 title text not null, resource_type text not null, resource_url text not null, description text, difficulty_level text,
 constraint learning_resources_topic_url_unique unique(topic_id,resource_url));
do $$ begin
 if not exists(select 1 from pg_catalog.pg_constraint where conname='learning_resources_topic_url_unique' and conrelid='public.learning_resources'::regclass) then
  alter table public.learning_resources add constraint learning_resources_topic_url_unique unique(topic_id,resource_url);
 end if;
end $$;
create table if not exists public.study_sessions (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references public.profiles(id) on delete cascade,
 task_id uuid references public.learning_tasks(id) on delete set null, duration_minutes integer not null check(duration_minutes>0), completed_at timestamptz not null default now());

create index if not exists assessments_user_completed_idx on public.assessments(user_id,completed_at desc);
create index if not exists performance_user_idx on public.topic_performance(user_id);
create index if not exists paths_user_created_idx on public.learning_paths(user_id,created_at desc);
create index if not exists tasks_path_date_idx on public.learning_tasks(learning_path_id,scheduled_date);
create index if not exists questions_subject_topic_idx on public.questions(subject_id,topic_id,difficulty_level);

-- Security-definer helper is private, has a pinned empty search_path, and checks the database role.
create or replace function private.is_admin() returns boolean language sql stable security definer set search_path=''
as $$ select exists(select 1 from public.profiles where id=(select auth.uid()) and role='admin') $$;
revoke all on function private.is_admin() from public,anon;
grant execute on function private.is_admin() to authenticated;
create or replace function private.handle_new_user() returns trigger language plpgsql security definer set search_path=''
as $$ begin
 insert into public.profiles(id,email,full_name) values(new.id,new.email,coalesce(new.raw_user_meta_data->>'full_name','Student')) on conflict(id) do nothing;
 return new;
end $$;
revoke all on function private.handle_new_user() from public,anon,authenticated;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function private.handle_new_user();

alter table public.profiles enable row level security;
alter table public.subjects enable row level security;
alter table public.topics enable row level security;
alter table public.questions enable row level security;
alter table public.assessments enable row level security;
alter table public.assessment_answers enable row level security;
alter table public.assessment_questions enable row level security;
alter table public.topic_performance enable row level security;
alter table public.learning_paths enable row level security;
alter table public.learning_tasks enable row level security;
alter table public.learning_resources enable row level security;
alter table public.study_sessions enable row level security;

drop policy if exists "read own profile" on public.profiles;
create policy "read own profile" on public.profiles for select to authenticated using(id=(select auth.uid()) or (select private.is_admin()));
drop policy if exists "update own profile" on public.profiles;
create policy "update own profile" on public.profiles for update to authenticated using(id=(select auth.uid()) and role='student') with check(id=(select auth.uid()) and role='student');
drop policy if exists "read catalog" on public.subjects;
create policy "read catalog" on public.subjects for select to authenticated using(true);
drop policy if exists "admin manages subjects" on public.subjects;
create policy "admin manages subjects" on public.subjects for all to authenticated using((select private.is_admin())) with check((select private.is_admin()));
drop policy if exists "read topics" on public.topics;
create policy "read topics" on public.topics for select to authenticated using(true);
drop policy if exists "admin manages topics" on public.topics;
create policy "admin manages topics" on public.topics for all to authenticated using((select private.is_admin())) with check((select private.is_admin()));
drop policy if exists "read questions" on public.questions;
create policy "read questions" on public.questions for select to authenticated using(true);
drop policy if exists "admin manages questions" on public.questions;
create policy "admin manages questions" on public.questions for all to authenticated using((select private.is_admin())) with check((select private.is_admin()));

-- Authenticated API requests write user-owned records under the caller's JWT and these RLS checks.
drop policy if exists "read own assessments" on public.assessments;
create policy "read own assessments" on public.assessments for select to authenticated using(user_id=(select auth.uid()) or (select private.is_admin()));
drop policy if exists "insert own assessments" on public.assessments;
create policy "insert own assessments" on public.assessments for insert to authenticated with check(user_id=(select auth.uid()));
drop policy if exists "update own assessments" on public.assessments;
create policy "update own assessments" on public.assessments for update to authenticated using(user_id=(select auth.uid())) with check(user_id=(select auth.uid()));
drop policy if exists "read answers through owned assessment" on public.assessment_answers;
create policy "read answers through owned assessment" on public.assessment_answers for select to authenticated using(exists(select 1 from public.assessments a where a.id=assessment_id and (a.user_id=(select auth.uid()) or (select private.is_admin()))));
drop policy if exists "insert answers through owned assessment" on public.assessment_answers;
create policy "insert answers through owned assessment" on public.assessment_answers for insert to authenticated with check(exists(select 1 from public.assessments a where a.id=assessment_id and a.user_id=(select auth.uid())));
drop policy if exists "read questions through owned assessment" on public.assessment_questions;
create policy "read questions through owned assessment" on public.assessment_questions for select to authenticated using(exists(select 1 from public.assessments a where a.id=assessment_id and (a.user_id=(select auth.uid()) or (select private.is_admin()))));
drop policy if exists "insert questions through owned assessment" on public.assessment_questions;
create policy "insert questions through owned assessment" on public.assessment_questions for insert to authenticated with check(exists(select 1 from public.assessments a where a.id=assessment_id and a.user_id=(select auth.uid())));
drop policy if exists "read own performance" on public.topic_performance;
create policy "read own performance" on public.topic_performance for select to authenticated using(user_id=(select auth.uid()) or (select private.is_admin()));
drop policy if exists "insert own performance" on public.topic_performance;
create policy "insert own performance" on public.topic_performance for insert to authenticated with check(user_id=(select auth.uid()));
drop policy if exists "update own performance" on public.topic_performance;
create policy "update own performance" on public.topic_performance for update to authenticated using(user_id=(select auth.uid())) with check(user_id=(select auth.uid()));
drop policy if exists "read own paths" on public.learning_paths;
create policy "read own paths" on public.learning_paths for select to authenticated using(user_id=(select auth.uid()) or (select private.is_admin()));
drop policy if exists "insert own paths" on public.learning_paths;
create policy "insert own paths" on public.learning_paths for insert to authenticated with check(user_id=(select auth.uid()));
drop policy if exists "read tasks through owned path" on public.learning_tasks;
create policy "read tasks through owned path" on public.learning_tasks for select to authenticated using(exists(select 1 from public.learning_paths p where p.id=learning_path_id and (p.user_id=(select auth.uid()) or (select private.is_admin()))));
drop policy if exists "insert tasks through owned path" on public.learning_tasks;
create policy "insert tasks through owned path" on public.learning_tasks for insert to authenticated with check(exists(select 1 from public.learning_paths p where p.id=learning_path_id and p.user_id=(select auth.uid())));
drop policy if exists "update tasks through owned path" on public.learning_tasks;
create policy "update tasks through owned path" on public.learning_tasks for update to authenticated using(exists(select 1 from public.learning_paths p where p.id=learning_path_id and p.user_id=(select auth.uid()))) with check(exists(select 1 from public.learning_paths p where p.id=learning_path_id and p.user_id=(select auth.uid())));
drop policy if exists "read resources" on public.learning_resources;
create policy "read resources" on public.learning_resources for select to authenticated using(true);
drop policy if exists "admin manages resources" on public.learning_resources;
create policy "admin manages resources" on public.learning_resources for all to authenticated using((select private.is_admin())) with check((select private.is_admin()));
drop policy if exists "read own sessions" on public.study_sessions;
create policy "read own sessions" on public.study_sessions for select to authenticated using(user_id=(select auth.uid()) or (select private.is_admin()));
drop policy if exists "insert own sessions" on public.study_sessions;
create policy "insert own sessions" on public.study_sessions for insert to authenticated with check(user_id=(select auth.uid()));

-- Table grants are needed in addition to RLS policies. RLS then narrows which rows/actions are allowed.
grant select, update on public.profiles to authenticated;
grant select on public.subjects, public.topics, public.questions, public.learning_resources to authenticated;
grant insert, update, delete on public.subjects, public.topics, public.questions, public.learning_resources to authenticated;
grant select on public.assessments, public.assessment_answers, public.topic_performance, public.learning_paths, public.learning_tasks, public.study_sessions to authenticated;
grant insert, update on public.assessments to authenticated;
grant insert on public.assessment_answers, public.learning_paths, public.study_sessions to authenticated;
grant select, insert on public.assessment_questions to authenticated;
grant insert, update on public.topic_performance, public.learning_tasks to authenticated;

insert into public.subjects(subject_name,description) values
 ('Data Structures','Core structures and algorithms'),('Java Programming','Java fundamentals and object-oriented programming'),
 ('Python Programming','Python programming fundamentals'),('Database Management Systems','Relational modeling and SQL'),
 ('Computer Networks','Networking protocols and layers')
on conflict(subject_name) do update set description=excluded.description;
insert into public.topics(subject_id,topic_name,description,difficulty_level)
select s.id,v.topic_name,v.description,'intermediate' from public.subjects s cross join (values
 ('Arrays','Indexed collections and common operations'),('Linked Lists','Node-based linear collections'),
 ('Stacks','Last-in first-out collections'),('Queues','First-in first-out collections'),('Trees','Hierarchical data structures'),
 ('Graphs','Vertex and edge relationships'),('Searching','Finding values in data'),('Sorting','Ordering data collections')
) as v(topic_name,description) where s.subject_name='Data Structures'
on conflict(subject_id,topic_name) do update set description=excluded.description;

commit;
