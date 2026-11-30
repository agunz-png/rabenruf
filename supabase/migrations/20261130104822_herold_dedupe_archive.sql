create schema if not exists private;

revoke all on schema private from public, anon, authenticated;
grant usage on schema private to service_role;

create table if not exists private.herold_dedupe_archive (
  event_id text primary key,
  status text not null,
  event jsonb not null,
  merged_into text not null,
  archived_at timestamptz not null default now()
);

alter table private.herold_dedupe_archive enable row level security;
revoke all on table private.herold_dedupe_archive from public, anon, authenticated, service_role;
