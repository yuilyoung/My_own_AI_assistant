-- Test-only Auth emulation for a new local PGlite database.
-- Use an empty in-memory database. Never apply this fixture to Supabase.
create role anon;
create role authenticated;
create role service_role bypassrls;

create schema auth;
create table auth.users (id uuid primary key);

create function auth.jwt() returns jsonb
    language sql stable
    as $$
        select coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb
    $$;

create function auth.uid() returns uuid
    language sql stable
    as $$ select (auth.jwt() ->> 'sub')::uuid $$;

grant usage on schema auth to anon, authenticated, service_role;
