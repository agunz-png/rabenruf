-- Approved by Andreas Gunz: reconcile the reviewed 2027 editions; never collapse different weekends.
select pg_advisory_xact_lock(81472027);
lock table public.herold_decisions, public.herold_duplicate_links, public.herold_update_requests in share row exclusive mode;
do $batch$
declare
  plans jsonb := $dedupe$[{"num":35,"keep":"eu-source-8d377b92bcc4fa66","keep_version":"2026-11-02 13:35:31.94+00","remove":[{"id":"eu-source-393dc3476bcc175b","version":"2026-10-05 05:23:10.849+00"}],"patch":{"tags":["Markt","Herold","Mittelalter"],"mergedSources":["https://www.mirimor.ch/kalender/","https://fyndling.de/e/ca80f4b699ceac8b"],"website":"https://urig-altdorf.ch/events/"},"public_id":"herold-eu-source-8d377b92bcc4fa66","oldStart":"2027-05-01","oldEnd":"2027-05-02"},{"num":36,"keep":"mittelalterkalender-3efa660d8aedadb3","keep_version":"2026-10-07 17:08:56.587+00","remove":[{"id":"eu-source-a8a8453ccff7cf76","version":"2026-10-05 05:15:44.528+00"}],"patch":{"tags":["Mittelalter","Herold"],"mergedSources":["https://www.mittelalterkalender.info/mittelaltermarkt/mittelalterfeste-2027-nach-bundesland.php","https://fyndling.de/e/46f57914b9a379a2"],"website":"https://historischefeste.de/bewerbung-veranstaltung/?form=16","venue":"Bettinger Mühle"},"public_id":"herold-mittelalterkalender-3efa660d8aedadb3","oldStart":"2027-09-17","oldEnd":"2027-09-19"},{"num":37,"keep":"eu-source-53aa662bd0620fb3","keep_version":"2026-10-31 19:58:49.494+00","remove":[{"id":"mittelalterkalender-49992425ac62483f","version":"2026-10-04 05:39:54.153+00"}],"patch":{"tags":["Markt","Herold","Mittelalter"],"mergedSources":["https://fyndling.de/e/25e170f4bdea3174","https://www.mittelalterkalender.info/mittelaltermarkt/mittelalterfeste-2027-nach-bundesland.php"],"name":"Mittelaltermarkt zu Hockenheim","website":"https://booking.mittelaltermarkt-freisen.de/2027-hockenheim"},"public_id":"herold-eu-source-53aa662bd0620fb3","oldStart":"2027-05-27","oldEnd":"2027-05-30"},{"num":38,"keep":"eu-source-74e1f3a92c5e700d","keep_version":"2026-10-31 19:58:38.416+00","remove":[{"id":"mittelalterkalender-67a1c73c899d5e5b","version":"2026-10-18 05:43:18.21+00"}],"patch":{"tags":["Markt","Herold","Mittelalter"],"mergedSources":["https://fyndling.de/e/cd04112c1b326f10","https://www.mittelalterkalender.info/mittelaltermarkt/mittelalterfeste-2027-nach-bundesland.php"],"name":"Mittelaltermarkt Bad Wildbad"},"public_id":"herold-eu-source-74e1f3a92c5e700d","oldStart":"2027-05-08","oldEnd":"2027-05-09"},{"num":39,"keep":"eu-source-07ba7edf9bb3098e","keep_version":"2026-12-23 17:02:48.394815+00","remove":[{"id":"eu-source-7a64ceb998518982","version":"2026-09-30 08:56:01.04+00"}],"patch":{"tags":["Markt","Herold","Mittelalter"],"mergedSources":["https://www.mirimor.ch/kalender/"]},"public_id":"herold-eu-source-07ba7edf9bb3098e","oldStart":"2027-10-10","oldEnd":"2027-10-11"},{"num":40,"keep":"mittelalterkalender-dffe5f66fa89f3e1","keep_version":"2026-10-04 05:25:58.478+00","remove":[{"id":"eu-source-12555af53ad61eea","version":"2026-11-03 07:04:22.767+00"}],"patch":{"tags":["Mittelalter","Herold","Markt"],"mergedSources":["https://www.mittelalterkalender.info/mittelaltermarkt/mittelalterfeste-2027-nach-bundesland.php","https://fyndling.de/e/5fe84cb256c9bffe"],"venue":"Königspfalz Tilleda","website":"http://www.corvos-die-raben.de/","pin_status":"approximate","pin_source":"city"},"public_id":"herold-mittelalterkalender-dffe5f66fa89f3e1","oldStart":"2027-07-31","oldEnd":"2027-08-01"}]$dedupe$::jsonb;
  find_links jsonb := '[]'::jsonb;
  expected jsonb := $dedupe$[{"id":"eu-source-7a64ceb998518982","version":"2026-09-30 08:56:01.04+00"},{"id":"mittelalterkalender-dffe5f66fa89f3e1","version":"2026-10-04 05:25:58.478+00"},{"id":"mittelalterkalender-49992425ac62483f","version":"2026-10-04 05:39:54.153+00"},{"id":"eu-source-a8a8453ccff7cf76","version":"2026-10-05 05:15:44.528+00"},{"id":"eu-source-393dc3476bcc175b","version":"2026-10-05 05:23:10.849+00"},{"id":"mittelalterkalender-3efa660d8aedadb3","version":"2026-10-07 17:08:56.587+00"},{"id":"mittelalterkalender-67a1c73c899d5e5b","version":"2026-10-18 05:43:18.21+00"},{"id":"eu-source-74e1f3a92c5e700d","version":"2026-10-31 19:58:38.416+00"},{"id":"eu-source-53aa662bd0620fb3","version":"2026-10-31 19:58:49.494+00"},{"id":"eu-source-8d377b92bcc4fa66","version":"2026-11-02 13:35:31.94+00"},{"id":"eu-source-12555af53ad61eea","version":"2026-11-03 07:04:22.767+00"},{"id":"eu-source-07ba7edf9bb3098e","version":"2026-12-23 17:02:48.394815+00"}]$dedupe$::jsonb;
  item jsonb; alias jsonb; check_row jsonb; current_row public.herold_decisions%rowtype;
  target text; old_id text; updated jsonb;
begin
  for check_row in select value from jsonb_array_elements(expected) loop
    select * into strict current_row from public.herold_decisions where event_id=check_row->>'id';
    if current_row.status <> 'approved' or current_row.event is null or current_row.updated_at <> (check_row->>'version')::timestamptz then
      raise exception 'Reviewed event changed; recheck %', check_row->>'id';
    end if;
    if exists(select 1 from public.herold_update_requests where status='pending' and event_id in (current_row.event_id, 'herold-'||current_row.event_id)) then
      raise exception 'Pending correction; recheck %',current_row.event_id;
    end if;
  end loop;
  for item in select value from jsonb_array_elements(plans) loop
    target := item->>'keep';
    for alias in select value from jsonb_array_elements(item->'remove') loop
      old_id := alias->>'id';
      if old_id=target or exists(select 1 from public.herold_duplicate_links where candidate_id=old_id and approved_event_id<>target) then raise exception 'Conflicting link %',old_id; end if;
      insert into private.herold_dedupe_archive(event_id,status,event,merged_into)
        select event_id,status,event,target from public.herold_decisions where event_id=old_id;
      update public.herold_duplicate_links set approved_event_id=target where approved_event_id=old_id and candidate_id<>target;
      insert into public.herold_duplicate_links(candidate_id,approved_event_id) values(old_id,target) on conflict(candidate_id) do nothing;
      update public.herold_decisions set status='rejected',event=null,updated_at=now() where event_id=old_id;
    end loop;
    select event || (item->'patch') into strict updated from public.herold_decisions where event_id=target;
    if updated->>'id' <> item->>'public_id' or (updated->>'start')::date>(updated->>'end')::date then raise exception 'Invalid canonical patch %',target; end if;
    if exists(select 1 from jsonb_array_elements(coalesce(updated->'dailyHours','[]'::jsonb)) h where h->>'date'<updated->>'start' or h->>'date'>updated->>'end') then raise exception 'Hours outside dates %',target; end if;
    update public.herold_decisions set event=updated,updated_at=now() where event_id=target;
  end loop;
  for item in select value from jsonb_array_elements(find_links) loop
    old_id:=item->>'id'; target:=item->>'target';
    if old_id=target or not exists(select 1 from public.herold_decisions where event_id=target and status='approved') or exists(select 1 from public.herold_decisions where event_id in (old_id,'herold-'||old_id) and status='approved') then raise exception 'Unexpected candidate status %',old_id; end if;
    if exists(select 1 from public.herold_duplicate_links where candidate_id=old_id and approved_event_id<>target) then raise exception 'Conflicting candidate link %',old_id; end if;
    insert into public.herold_duplicate_links(candidate_id,approved_event_id) values(old_id,target) on conflict(candidate_id) do nothing;
  end loop;
end $batch$;

