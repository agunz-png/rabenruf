-- Normalize only a date-labelled, single-day French festival title. The existing
-- exclusion constraint handles overlap atomically, even for parallel approvals.
create or replace function private.herold_festival_reservation_name(value jsonb)
returns text
language plpgsql immutable
set search_path = pg_catalog, pg_temp
as $$
declare
  original text := coalesce(value->>'name','');
  result text := private.herold_duplicate_normalize(original);
  starts text := value->>'start';
  ends text := coalesce(nullif(value->>'end',''),starts);
  parts text[];
  suffix text[];
  on_date date;
  weekdays text[] := array['lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche'];
  months text[] := array['janvier','fevrier','mars','avril','mai','juin','juillet','aout','septembre','octobre','novembre','decembre'];
begin
  if lower(coalesce(value->>'country','')) not in ('frankreich','france')
     or starts is null or starts <> ends or starts !~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}$' then return result; end if;
  parts := regexp_match(original, '^([^:–—]+?)[[:space:]]*(?:[:–—]|[[:space:]]-[[:space:]])[[:space:]]*(.+)$');
  if parts is null or length(trim(parts[1])) < 12 or array_length(regexp_split_to_array(trim(parts[1]),'[[:space:]]+'),1)<3
     or translate(lower(parts[1]),'éèêëàâäôöûùüîïç','eeeeaaaoouuuiic') !~ '(medieval|fete historique|du moyen age)' then return result; end if;
  suffix := regexp_match(translate(lower(trim(parts[2])),'éèêëàâäôöûùüîïç','eeeeaaaoouuuiic'),
       '^(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)[[:space:]]+([0-9]{1,2})(?:er)?[[:space:]]+([a-z]+)[[:space:]]+(20[0-9]{2})$');
  if suffix is null then return result; end if;
  begin on_date := starts::date; exception when datetime_field_overflow or invalid_datetime_format then return result; end;
  if suffix[1] = weekdays[extract(isodow from on_date)::int]
     and suffix[2]::int = extract(day from on_date)::int
     and suffix[3] = months[extract(month from on_date)::int]
     and suffix[4]::int = extract(year from on_date)::int then
    return private.herold_duplicate_normalize(trim(parts[1]));
  end if;
  return result;
end;
$$;
revoke all on function private.herold_festival_reservation_name(jsonb) from public, anon, authenticated;
grant execute on function private.herold_festival_reservation_name(jsonb) to service_role;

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

  normalized_name := private.herold_festival_reservation_name(new.event);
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

-- Self-check rule before installing/backfilling any reservation values.
do $$
declare
  parent jsonb := '{"name":"Les Médiévales de Gourdon","country":"Frankreich","start":"2027-08-01","end":"2027-08-02"}';
  child jsonb := '{"name":"Les Médiévales de Gourdon : Dimanche 1er Août 2027","country":"Frankreich","start":"2027-08-01","end":"2027-08-01"}';
  key text := private.herold_festival_reservation_name(parent);
begin
  if private.herold_festival_reservation_name(child) <> key
     or private.herold_festival_reservation_name(child || '{"name":"Les Médiévales de Gourdon : Lundi 2 Août 2027","start":"2027-08-02","end":"2027-08-02"}') <> key
     or private.herold_festival_reservation_name(child || '{"start":"2027-08-03","end":"2027-08-03"}') = key
     or private.herold_festival_reservation_name(child || '{"name":"Les Médiévales de Gourdon : Dimanche 1er Août 2027 - Tournoi"}') = key
     or private.herold_festival_reservation_name(child || '{"country":"Schweiz"}') = key then
    raise exception 'Festival day normalization test failed';
  end if;
end $$;

-- The three exact Gourdon source records were independently verified as one edition.
-- Preserve both day records in the private archive and permanently link aliases.
-- Guard row versions; never overwrite a newer user edit.
do $$
declare
  target constant text := 'datatourisme-bd3004c9-6779-3d2b-b343-c1b8e7af76d4-2027-08-01';
  day1 constant text := 'datatourisme-8467c949-1de0-3979-a13f-35d26b8baa07-2027-08-01';
  day2 constant text := 'datatourisme-9bd91672-a8fe-38df-97ff-128a7080e47f-2027-08-02';
  keep_row public.herold_decisions%rowtype;
  first_row public.herold_decisions%rowtype;
  second_row public.herold_decisions%rowtype;
begin
  select * into strict keep_row from public.herold_decisions where event_id=target for update;
  select * into strict first_row from public.herold_decisions where event_id=day1 for update;
  select * into strict second_row from public.herold_decisions where event_id=day2 for update;
  if keep_row.status <> 'approved' or first_row.status <> 'approved' or second_row.status <> 'approved'
     or keep_row.updated_at <> '2026-12-24 13:39:44.756+00'::timestamptz
     or first_row.updated_at <> '2026-12-24 13:40:04.26+00'::timestamptz
     or second_row.updated_at <> '2026-12-24 13:40:19.976+00'::timestamptz
     or first_row.event->>'hours' <> '09:30–23:00'
     or second_row.event->>'hours' <> '09:30–23:00'
     or exists (select 1 from public.herold_update_requests where event_id in (target,day1,day2,'herold-'||target,'herold-'||day1,'herold-'||day2) and status='pending')
     or exists (select 1 from public.herold_duplicate_links where candidate_id in (day1,day2) and approved_event_id<>target) then
    raise exception 'Gourdon changed since review; stop and recheck';
  end if;
  insert into private.herold_dedupe_archive(event_id,status,event,merged_into)
  values(day1,first_row.status,first_row.event,target),(day2,second_row.status,second_row.event,target);
  insert into public.herold_duplicate_links(candidate_id,approved_event_id)
  values(day1,target),(day2,target) on conflict(candidate_id) do nothing;
  update public.herold_decisions set status='rejected',event=null,updated_at=now() where event_id in (day1,day2);
  update public.herold_decisions set event=keep_row.event || jsonb_build_object(
    'dailyHours','[{"date":"2027-08-01","open":"09:30","close":"23:00"},{"date":"2027-08-02","open":"09:30","close":"23:00"}]'::jsonb,
    'festivalDaySources',jsonb_build_array(
      jsonb_build_object('id',day1,'source',first_row.event->>'source','source_creator','OT Gourdon','source_updated_at','2026-12-22'),
      jsonb_build_object('id',day2,'source',second_row.event->>'source','source_creator','OT Gourdon','source_updated_at','2026-12-22')),
    'info',coalesce(keep_row.event->>'info','') || chr(10) || 'Tageszeiten: DATAtourisme; Datenanbieter: OT Gourdon; Datenstand: 2026-12-22'
  ),updated_at=now() where event_id=target;
end $$;

-- Recompute normalized reservations only when the new rule actually changes the key.
-- Any unresolved overlap aborts the migration, never silently discards an approval.
update private.herold_event_dedupe_reservations r
set normalized_name=private.herold_festival_reservation_name(d.event)
from public.herold_decisions d
where r.event_id=d.event_id and d.status='approved'
  and r.normalized_name<>private.herold_festival_reservation_name(d.event);
