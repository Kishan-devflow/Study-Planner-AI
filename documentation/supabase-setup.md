# Set up EduPath AI in Supabase

## 1. Create the Supabase project

1. Sign in to [Supabase](https://supabase.com/dashboard) and select **New project**.
2. Choose your organization, enter a project name, set a strong database password, and choose the nearest region.
3. Wait until the project status is **Healthy**.

## 2. Create the tables and security policies

1. In the Supabase project, open **SQL Editor** and choose **New query**.
2. Open this repository's [`database/schema.sql`](../database/schema.sql), copy the entire file into the editor, and click **Run**.
3. Confirm the query completes without an error. The script creates the profiles, catalog, assessment, performance, path, task, resource, and session tables; enables RLS; adds ownership policies; and inserts the five subject rows plus eight Data Structures topics.

## 3. Load the demo questions and curated links

1. In **SQL Editor**, choose **New query**.
2. Copy all of [`database/seed_demo.sql`](../database/seed_demo.sql) into the editor and click **Run**.
3. At the bottom of the query results, verify `demo_questions` is **40** and `curated_resources` is **9**.

## 4. Configure authentication

1. Open **Authentication → Providers** and enable **Email**.
2. For a class demo, set the allowed site URL and redirect URL to your eventual hosted frontend URL. For local auth development, also add `http://localhost:5173/**` to the redirect URL allow-list.
3. Review **Authentication → URL Configuration** before enabling email confirmation or password reset emails.
4. New Auth users automatically receive a `profiles` row from the database trigger. Do not insert students directly into `profiles`; create accounts through Supabase Auth.

## 5. Check the setup

Open **Table Editor** and confirm these tables exist: `profiles`, `subjects`, `topics`, `questions`, `assessments`, `assessment_answers`, `topic_performance`, `learning_paths`, `learning_tasks`, `learning_resources`, and `study_sessions`. In the SQL Editor, you can also run:

```sql
select subject_name from public.subjects order by subject_name;

select t.topic_name, count(q.id) as question_count
from public.topics t
join public.subjects s on s.id = t.subject_id
left join public.questions q on q.topic_id = t.id
where s.subject_name = 'Data Structures'
group by t.topic_name
order by t.topic_name;
```

Each of the eight Data Structures topics should show five questions. RLS intentionally prevents anonymous access and prevents a student from writing scores or changing another user's data directly from a browser.

## Important: connect the application

Running these SQL files creates and seeds the Supabase database. **The current EduPath demo API still uses local SQLite; running the SQL does not connect the app to Supabase.** Before using this database from the app, implement the Supabase API adapter and validate each request's Supabase access token on the FastAPI backend. Keep the service-role key only in the backend environment; never place it in a `VITE_` variable or frontend code. The schema intentionally makes personal result rows read-only to browser clients so the trusted API can compute and write scores.
