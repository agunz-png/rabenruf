create table public.rabenruf_usage_daily (
  day date not null,
  environment text not null check (environment in ('test','live')),
  device_id uuid not null,
  kind text not null check (kind in ('open','page','event')),
  target text not null default '',
  hits integer not null default 1 check (hits > 0),
  primary key (day, environment, device_id, kind, target)
);
alter table public.rabenruf_usage_daily enable row level security;
revoke all on public.rabenruf_usage_daily from public, anon, authenticated;

create function public.rabenruf_record_usage(p_environment text, p_device uuid, p_kind text, p_target text)
returns boolean language plpgsql security definer set search_path = '' as $$
declare
  d date := (now() at time zone 'Europe/Zurich')::date;
  total bigint;
begin
  if p_environment is null or p_environment not in ('test','live') or p_device is null
     or p_kind is null or p_kind not in ('open','page','event') or p_target is null then return false; end if;
  if (p_kind = 'open' and p_target <> '')
     or (p_kind = 'page' and p_target not in ('home','calendar','mapPage','favorites','soon','contact','herold'))
     or (p_kind = 'event' and (length(p_target) > 120 or p_target !~ '^[A-Za-z0-9_-]+$')) then return false; end if;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_device::text || d::text, 0));
  select coalesce(sum(hits),0) into total from public.rabenruf_usage_daily
    where day = d and device_id = p_device;
  if total >= 500 then return false; end if;
  insert into public.rabenruf_usage_daily(day,environment,device_id,kind,target)
    values(d,p_environment,p_device,p_kind,p_target)
    on conflict (day,environment,device_id,kind,target) do update
    set hits = public.rabenruf_usage_daily.hits + 1;
  return true;
end $$;
revoke all on function public.rabenruf_record_usage(text,uuid,text,text) from public;
grant execute on function public.rabenruf_record_usage(text,uuid,text,text) to anon, authenticated;

create function public.rabenruf_usage_report(p_environment text, p_days integer default 30)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  today date := (now() at time zone 'Europe/Zurich')::date;
  first_day date;
  result jsonb;
begin
  if not exists (select 1 from auth.users where id = auth.uid()
    and lower(email) = 'agunz@bluewin.ch' and email_confirmed_at is not null) then
    raise exception 'Nicht berechtigt' using errcode = '42501';
  end if;
  if p_environment is null or p_environment not in ('test','live') or p_days is null or p_days not in (7,30,90) then
    raise exception 'Ungültige Auswahl' using errcode = '22023';
  end if;
  first_day := today - (p_days - 1);
  with scoped as (
    select * from public.rabenruf_usage_daily where environment = p_environment and day between first_day and today
  ), daily as (
    select g.d::date as day,
      coalesce(sum(s.hits) filter (where s.kind='open'),0) as opens,
      count(distinct s.device_id) as devices
    from generate_series(first_day::timestamp,today::timestamp,interval '1 day') as g(d)
    left join scoped s on s.day=g.d::date group by g.d order by g.d
  ), pages as (
    select target, sum(hits) as hits from scoped where kind='page' group by target order by sum(hits) desc
  ), events as (
    select target, sum(hits) as hits from scoped where kind='event' group by target order by sum(hits) desc limit 10
  )
  select jsonb_build_object(
    'opens', (select coalesce(sum(hits),0) from scoped where kind='open'),
    'device_days', (select coalesce(sum(devices),0) from daily),
    'days', (select coalesce(jsonb_agg(to_jsonb(daily) order by day),'[]'::jsonb) from daily),
    'pages', (select coalesce(jsonb_agg(to_jsonb(pages) order by hits desc),'[]'::jsonb) from pages),
    'events', (select coalesce(jsonb_agg(to_jsonb(events) order by hits desc),'[]'::jsonb) from events)
  ) into result;
  return result;
end $$;
revoke all on function public.rabenruf_usage_report(text,integer) from public, anon;
grant execute on function public.rabenruf_usage_report(text,integer) to authenticated;
