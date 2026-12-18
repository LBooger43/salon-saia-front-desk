-- Salon Saia app: private messages from a manager to one team member.
--   * Only a manager can start one, and only with someone who isn't a manager.
--   * That team member can reply once a manager has written to them.
--   * The team member and the managers can read it. Nobody else on the team can.
--   * No phone notifications yet (the notify function lives in Supabase), so nothing is sent out.
-- Run once in the Supabase SQL Editor. Safe to run more than once.

create table if not exists private_messages (
  id uuid primary key default gen_random_uuid(),
  staff_email text not null,                       -- the team member this conversation is with
  body text not null check (length(trim(body)) between 1 and 2000),
  created_by text not null default lower(coalesce(auth.jwt()->>'email', '')),
  created_at timestamptz not null default now()
);
create index if not exists private_messages_thread_idx on private_messages (staff_email, created_at);
alter table private_messages enable row level security;

-- who read each conversation up to when (for the unread count)
create table if not exists private_reads (
  reader text not null,
  staff_email text not null,
  read_at timestamptz not null default now(),
  primary key (reader, staff_email)
);
alter table private_reads enable row level security;

-- every new message is stamped with the sender and a clean email
create or replace function pm_stamp() returns trigger language plpgsql security definer set search_path = public as $$
begin
  new.created_by := lower(coalesce(auth.jwt()->>'email', ''));
  new.staff_email := lower(trim(new.staff_email));
  new.created_at := now();
  return new;
end $$;
drop trigger if exists pm_stamp on private_messages;
create trigger pm_stamp before insert on private_messages for each row execute function pm_stamp();

-- may I send a message in this conversation?
create or replace function pm_can_send(p_staff text) returns boolean language sql stable security definer set search_path = public as $$
  select case
    when is_manager() then
      lower(trim(p_staff)) <> lower(coalesce(auth.jwt()->>'email', ''))
      and exists (select 1 from staff where lower(email) = lower(trim(p_staff)) and role <> 'manager')
    else
      is_staff() and lower(trim(p_staff)) = lower(coalesce(auth.jwt()->>'email', ''))
      and exists (select 1 from private_messages where staff_email = lower(trim(p_staff)))
  end
$$;
grant execute on function pm_can_send(text) to authenticated;

drop policy if exists pm_read on private_messages;
drop policy if exists pm_add on private_messages;
create policy pm_read on private_messages for select to authenticated
  using (is_manager() or (is_staff() and staff_email = lower(coalesce(auth.jwt()->>'email', ''))));
create policy pm_add on private_messages for insert to authenticated
  with check (created_by = lower(coalesce(auth.jwt()->>'email', '')) and pm_can_send(staff_email));
-- no update or delete policies: messages can't be edited or removed from the app

drop policy if exists pr_read on private_reads;
create policy pr_read on private_reads for select to authenticated
  using (reader = lower(coalesce(auth.jwt()->>'email', '')));

-- mark a conversation as read
create or replace function private_read(p_staff text) returns void language plpgsql security definer set search_path = public as $$
declare s text := lower(trim(p_staff)); me text := lower(coalesce(auth.jwt()->>'email', ''));
begin
  if me = '' then return; end if;
  if not (is_manager() or (is_staff() and s = me)) then return; end if;
  insert into private_reads (reader, staff_email, read_at) values (me, s, now())
    on conflict (reader, staff_email) do update set read_at = excluded.read_at;
end $$;
grant execute on function private_read(text) to authenticated;

-- new messages show up without refreshing (the rules above still decide who gets them)
do $$ begin alter publication supabase_realtime add table private_messages; exception when others then null; end $$;
