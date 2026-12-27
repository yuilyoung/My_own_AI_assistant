begin;

create table public.assistant_memory_backups (
    owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
    memory_id uuid not null,
    text text not null check (char_length(text) between 1 and 500 and length(btrim(text)) > 0),
    created_at timestamptz not null default now(),
    primary key (owner_id, memory_id)
);

create index assistant_memory_backups_owner_created_idx
    on public.assistant_memory_backups (owner_id, created_at desc, memory_id);

alter table public.assistant_memory_backups enable row level security;
alter table public.assistant_memory_backups force row level security;

revoke all on public.assistant_memory_backups from public, anon, authenticated, service_role;
grant select, delete on public.assistant_memory_backups to authenticated;
grant insert (memory_id, text) on public.assistant_memory_backups to authenticated;

create policy "list own assistant backups"
    on public.assistant_memory_backups for select to authenticated
    using (
        owner_id = (select auth.uid())
        and ((select auth.jwt()) -> 'is_anonymous') = 'false'::jsonb
    );

create policy "create own assistant backups"
    on public.assistant_memory_backups for insert to authenticated
    with check (
        owner_id = (select auth.uid())
        and ((select auth.jwt()) -> 'is_anonymous') = 'false'::jsonb
    );

create policy "remove own assistant backups"
    on public.assistant_memory_backups for delete to authenticated
    using (
        owner_id = (select auth.uid())
        and ((select auth.jwt()) -> 'is_anonymous') = 'false'::jsonb
    );

commit;
