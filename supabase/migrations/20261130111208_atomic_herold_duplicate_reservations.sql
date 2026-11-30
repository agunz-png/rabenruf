create extension if not exists btree_gist with schema extensions;

create or replace function private.herold_duplicate_normalize(value text)
returns text
language sql
immutable
set search_path = pg_catalog
as $$
  select trim(regexp_replace(
    regexp_replace(
      regexp_replace(lower(coalesce(value, '')),
        'mittelalter[ -]+markt', 'mittelaltermarkt', 'g'),
      '\m(im|in|am|an|der|die|das|dem|den)\M', ' ', 'g'),
    '[^a-z0-9äöüß]+', ' ', 'g'));
$$;

revoke all on function private.herold_duplicate_normalize(text) from public, anon, authenticated;
grant execute on function private.herold_duplicate_normalize(text) to service_role;

create table private.herold_event_dedupe_reservations (
  event_id text primary key,
  normalized_name text not null,
  normalized_city text not null,
  normalized_country text not null,
  starts_on date not null,
  ends_on date not null,
  event_period daterange generated always as (daterange(starts_on, ends_on, '[]')) stored,
  constraint herold_event_dedupe_valid_range check (ends_on >= starts_on),
  constraint herold_event_dedupe_no_overlap
    exclude using gist (
      normalized_name with =,
      normalized_city with =,
      normalized_country with =,
      event_period with &&
    )
);

alter table private.herold_event_dedupe_reservations enable row level security;
revoke all on table private.herold_event_dedupe_reservations from public, anon, authenticated;
grant select, insert, update, delete on table private.herold_event_dedupe_reservations to service_role;

-- Backfill reservations so the exclusion constraint also covers existing approvals.
insert into private.herold_event_dedupe_reservations (
  event_id, normalized_name, normalized_city, normalized_country, starts_on, ends_on
)
select
  event_id,
  private.herold_duplicate_normalize(event->>'name'),
  private.herold_duplicate_normalize(event->>'city'),
  private.herold_duplicate_normalize(event->>'country'),
  (event->>'start')::date,
  coalesce(nullif(event->>'end',''),event->>'start')::date
from public.herold_decisions
where status='approved'
  and event is not null
  and (event->>'start') ~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}$'
  and coalesce(nullif(event->>'end',''),event->>'start') ~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}$'
  and private.herold_duplicate_normalize(event->>'name') <> ''
  and private.herold_duplicate_normalize(event->>'city') <> ''
  and private.herold_duplicate_normalize(event->>'country') <> '';

create or replace function private.sync_herold_event_dedupe_reservation()
returns trigger
language plpgsql
set search_path = pg_catalog, pg_temp
as $$
declare
  normalized_name text;
  normalized_city text;
  normalized_country text;
  starts_text text;
  ends_text text;
begin
  if tg_op = 'DELETE' then
    delete from private.herold_event_dedupe_reservations where event_id = old.event_id;
    return old;
  end if;

  if new.status <> 'approved' or new.event is null then
    delete from private.herold_event_dedupe_reservations where event_id = new.event_id;
    return new;
  end if;

  normalized_name := private.herold_duplicate_normalize(new.event->>'name');
  normalized_city := private.herold_duplicate_normalize(new.event->>'city');
  normalized_country := private.herold_duplicate_normalize(new.event->>'country');
  starts_text := new.event->>'start';
  ends_text := coalesce(nullif(new.event->>'end',''), starts_text);

  -- Incomplete legacy records are not indexed; the Edge Function validates new approvals.
  if normalized_name = '' or normalized_city = '' or normalized_country = ''
     or starts_text !~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}$'
     or ends_text !~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}$' then
    delete from private.herold_event_dedupe_reservations where event_id = new.event_id;
    return new;
  end if;

  insert into private.herold_event_dedupe_reservations (
    event_id, normalized_name, normalized_city, normalized_country, starts_on, ends_on
  ) values (
    new.event_id, normalized_name, normalized_city, normalized_country,
    starts_text::date, ends_text::date
  )
  on conflict (event_id) do update set
    normalized_name = excluded.normalized_name,
    normalized_city = excluded.normalized_city,
    normalized_country = excluded.normalized_country,
    starts_on = excluded.starts_on,
    ends_on = excluded.ends_on;

  return new;
exception
  when exclusion_violation then
    raise exception 'DUPLICATE_EVENT: another approved event has the same normalized name and location with overlapping dates'
      using errcode = '23505';
end;
$$;

revoke all on function private.sync_herold_event_dedupe_reservation() from public, anon, authenticated;
grant execute on function private.sync_herold_event_dedupe_reservation() to service_role;

drop trigger if exists herold_event_dedupe_reservation_trigger on public.herold_decisions;
create trigger herold_event_dedupe_reservation_trigger
after insert or update of status, event or delete on public.herold_decisions
for each row execute function private.sync_herold_event_dedupe_reservation();
