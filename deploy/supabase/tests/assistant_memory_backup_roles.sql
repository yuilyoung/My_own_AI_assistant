-- Test only. Run after the fixture and the real migration in a new PGlite database.
begin;
insert into auth.users (id) values
    ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'),
    ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb');

set local role anon;
do $$
begin
    begin
        perform count(*) from public.assistant_memory_backups;
        raise exception 'anon unexpectedly has table access';
    exception when insufficient_privilege then null;
    end;
end $$;
reset role;

set local role service_role;
do $$
begin
    begin
        perform count(*) from public.assistant_memory_backups;
        raise exception 'service_role unexpectedly has table access';
    exception when insufficient_privilege then null;
    end;
end $$;
reset role;

set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","is_anonymous":false}', true);
insert into public.assistant_memory_backups (memory_id, text) values
    ('11111111-1111-4111-8111-111111111111', 'A original'),
    ('33333333-3333-4333-8333-333333333333', 'A private');
insert into public.assistant_memory_backups (memory_id, text)
    values ('11111111-1111-4111-8111-111111111111', 'duplicate changed')
    on conflict (owner_id, memory_id) do nothing;

do $$
begin
    if (select text from public.assistant_memory_backups
        where memory_id = '11111111-1111-4111-8111-111111111111') <> 'A original' then
        raise exception 'retry did not preserve the original';
    end if;
    if (select count(*) from public.assistant_memory_backups
        where owner_id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa') <> 2 then
        raise exception 'database did not set owner from the test JWT';
    end if;
    begin
        insert into public.assistant_memory_backups (owner_id, memory_id, text)
        values ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb', '22222222-2222-4222-8222-222222222222', 'wrong owner');
        raise exception 'caller was able to supply an owner';
    exception when insufficient_privilege then null;
    end;
    begin
        update public.assistant_memory_backups set text = 'mutated';
        raise exception 'caller was able to update';
    exception when insufficient_privilege then null;
    end;
    begin
        insert into public.assistant_memory_backups (memory_id, text)
        values ('22222222-2222-4222-8222-222222222222', repeat('a', 501));
        raise exception 'caller exceeded the text limit';
    exception when check_violation then null;
    end;
end $$;

select set_config('request.jwt.claims', '{"sub":"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb","is_anonymous":false}', true);
insert into public.assistant_memory_backups (memory_id, text)
    values ('11111111-1111-4111-8111-111111111111', 'B independent copy');

do $$
declare
    deleted integer;
begin
    if (select count(*) from public.assistant_memory_backups
        where text = 'B independent copy') <> 1
        or (select count(*) from public.assistant_memory_backups) <> 1 then
        raise exception 'B can see rows owned by A or cannot see its own';
    end if;
    delete from public.assistant_memory_backups
        where memory_id = '33333333-3333-4333-8333-333333333333';
    get diagnostics deleted = row_count;
    if deleted <> 0 then
        raise exception 'B was able to delete A data';
    end if;
    delete from public.assistant_memory_backups
        where text = 'B independent copy';
    get diagnostics deleted = row_count;
    if deleted <> 1 then
        raise exception 'B was unable to delete its own data';
    end if;
end $$;

select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","is_anonymous":true}', true);
do $$
begin
    if (select count(*) from public.assistant_memory_backups) <> 0 then
        raise exception 'anonymous Auth account can read a permanent account backup';
    end if;
    begin
        insert into public.assistant_memory_backups (memory_id, text)
        values ('22222222-2222-4222-8222-222222222222', 'anonymous copy');
        raise exception 'anonymous Auth account was able to back up';
    exception when insufficient_privilege then null;
    end;
end $$;

select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","is_anonymous":"false"}', true);
do $$
declare
    deleted integer;
begin
    if (select count(*) from public.assistant_memory_backups) <> 0 then
        raise exception 'string false was accepted as a permanent account claim';
    end if;
    begin
        insert into public.assistant_memory_backups (memory_id, text)
        values ('22222222-2222-4222-8222-222222222222', 'type-confused copy');
        raise exception 'string false claim was accepted for insert';
    exception when insufficient_privilege then null;
    end;
    delete from public.assistant_memory_backups;
    get diagnostics deleted = row_count;
    if deleted <> 0 then
        raise exception 'string false claim was accepted for delete';
    end if;
end $$;

reset role;
delete from auth.users where id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","is_anonymous":false}', true);
do $$
begin
    if (select count(*) from public.assistant_memory_backups) <> 0 then
        raise exception 'deleting the Auth account did not remove its backups';
    end if;
end $$;
rollback;
