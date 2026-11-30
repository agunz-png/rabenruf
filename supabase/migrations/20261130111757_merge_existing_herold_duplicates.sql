-- Reconcile the duplicate approvals present on 2026-11-30.
-- Removed rows are preserved in private.herold_dedupe_archive and in the
-- duplicate-link table, so this migration is safe to re-run.

select pg_advisory_xact_lock(81472027);

create temporary table herold_dedupe_plan (
  remove_id text primary key,
  keep_id text not null
) on commit drop;

insert into herold_dedupe_plan(remove_id, keep_id) values
  ('herold-eu-source-1fec229786a957ca','eu-source-1fec229786a957ca'),
  ('herold-eu-source-e18ad407b3e0e22f','eu-source-e18ad407b3e0e22f'),
  ('eu-source-f3a762cebcbf9bf8','fr-fournols-2026'),
  ('herold-eu-source-91e41109befc10ef','eu-source-91e41109befc10ef'),
  ('eu-source-026cfd9f4d795477','eu-source-165bd4c9560ca788'),
  ('eu-source-b3988deb40e93fc3','eu-source-165bd4c9560ca788'),
  ('herold-eu-source-0f07d63283d86a75','eu-source-0f07d63283d86a75'),
  ('eu-source-4b4509f7427f41f3','fr-moutiers-en-retz-2026'),
  ('eu-source-0318704383121bdc','mittelalterkalender-e2b4317066ccda40'),
  ('herold-mittelalterkalender-7e273d8063a7b993','mittelalterkalender-7e273d8063a7b993'),
  ('herold-eu-source-3e086bc625849061','eu-source-3e086bc625849061'),
  ('mittelalterkalender-708339b7f35ba992','eu-source-4da4d7cddf82be85'),
  ('herold-mittelalterkalender-3b9423daaebfc2da','mittelalterkalender-3b9423daaebfc2da'),
  ('mittelalterkalender-0adca20ff3c173c8','eu-source-0946aeac9908c275'),
  ('herold-eu-source-455d7240db12ac91','eu-source-455d7240db12ac91'),
  ('herold-eu-source-aaefdaa90fa8a438','eu-source-aaefdaa90fa8a438');

insert into private.herold_dedupe_archive(event_id,status,event,merged_into)
select d.event_id,d.status,d.event,p.keep_id
from herold_dedupe_plan p
join public.herold_decisions d on d.event_id=p.remove_id
on conflict(event_id) do nothing;

update public.herold_duplicate_links l
set approved_event_id=p.keep_id
from herold_dedupe_plan p
where l.approved_event_id=p.remove_id;

insert into public.herold_duplicate_links(candidate_id,approved_event_id)
select remove_id,keep_id from herold_dedupe_plan
on conflict(candidate_id) do update set approved_event_id=excluded.approved_event_id;

delete from public.herold_decisions d
using herold_dedupe_plan p
where d.event_id=p.remove_id;

with members as (
  select p.keep_id,d.event_id,d.event
  from herold_dedupe_plan p
  join public.herold_decisions d on d.event_id=p.keep_id
  union all
  select p.keep_id,a.event_id,a.event
  from herold_dedupe_plan p
  join private.herold_dedupe_archive a on a.event_id=p.remove_id
), merged as (
  select keep_id,
    min((event->>'start')::date) as start_date,
    max(coalesce(nullif(event->>'end',''),event->>'start')::date) as end_date,
    jsonb_agg(distinct tag order by tag) filter(where tag is not null) as tags,
    (array_agg(nullif(event->>'website','') order by (event_id=keep_id) desc) filter(where nullif(event->>'website','') is not null))[1] as website,
    (array_agg(nullif(event->>'organizer','') order by (event_id=keep_id) desc) filter(where nullif(event->>'organizer','') is not null))[1] as organizer,
    (array_agg(nullif(event->>'venue','') order by (event_id=keep_id) desc) filter(where nullif(event->>'venue','') is not null))[1] as venue,
    (array_agg(nullif(event->>'address','') order by (event_id=keep_id) desc) filter(where nullif(event->>'address','') is not null))[1] as address,
    (array_agg(nullif(event->>'flyer','') order by (event_id=keep_id) desc) filter(where nullif(event->>'flyer','') is not null))[1] as flyer,
    (array_agg(nullif(event->>'hours','') order by (event_id=keep_id) desc) filter(where nullif(event->>'hours','') is not null))[1] as hours,
    (array_agg(nullif(event->>'source','') order by (event_id=keep_id) desc) filter(where nullif(event->>'source','') is not null))[1] as source,
    (array_agg(nullif(event->>'info','') order by (event_id=keep_id) desc) filter(where nullif(event->>'info','') is not null))[1] as info,
    (array_agg(nullif(event->'lat','null'::jsonb) order by (event_id=keep_id) desc) filter(where nullif(event->'lat','null'::jsonb) is not null))[1] as lat,
    (array_agg(nullif(event->'lng','null'::jsonb) order by (event_id=keep_id) desc) filter(where nullif(event->'lng','null'::jsonb) is not null))[1] as lng,
    jsonb_agg(distinct daily_hour) filter(where daily_hour is not null) as daily_hours
  from members
  left join lateral jsonb_array_elements_text(
    case when jsonb_typeof(event->'tags')='array' then event->'tags' else '[]'::jsonb end
  ) tag on true
  left join lateral jsonb_array_elements(
    case when jsonb_typeof(event->'dailyHours')='array' then event->'dailyHours' else '[]'::jsonb end
  ) daily_hour on true
  group by keep_id
)
update public.herold_decisions d
set event=d.event || jsonb_build_object(
  'start',m.start_date::text,
  'end',m.end_date::text,
  'date',case when m.start_date=m.end_date then m.start_date::text else m.start_date::text||' bis '||m.end_date::text end,
  'tags',coalesce(m.tags,'[]'::jsonb),
  'dailyHours',coalesce(m.daily_hours,'[]'::jsonb),
  'website',coalesce(m.website,''),
  'organizer',coalesce(m.organizer,''),
  'venue',coalesce(m.venue,''),
  'address',coalesce(m.address,''),
  'flyer',coalesce(m.flyer,''),
  'hours',coalesce(m.hours,''),
  'source',coalesce(m.source,''),
  'info',coalesce(m.info,''),
  'lat',coalesce(m.lat,'null'::jsonb),
  'lng',coalesce(m.lng,'null'::jsonb)
),
updated_at=now()
from merged m
where d.event_id=m.keep_id;
