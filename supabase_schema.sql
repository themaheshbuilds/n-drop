-- Run this in your Supabase SQL Editor to create the tables for N DROP (online version)

create table if not exists public.entries (
  id text primary key,
  title text not null,
  topic text not null default 'General',
  subtopic text not null default '',
  priority integer not null default 50,
  description text not null default '',
  details text not null default '',
  link text not null default '',
  date text not null,
  slot text not null default 'Morning',
  created_at bigint not null default 0
);

alter table public.entries add column if not exists details text not null default '';
alter table public.entries add column if not exists subtopic text not null default '';
alter table public.entries add column if not exists priority integer not null default 50;

create table if not exists public.schedule (
  date text primary key,
  morning boolean not null default false,
  evening boolean not null default false
);

-- ============================================================================
-- SECURITY LOCKDOWN (REQUIRED FOR PRODUCTION SUPABASE)
-- Run these statements in Supabase SQL Editor and set Vercel's SUPABASE_KEY
-- to your Supabase secret/service_role key (NEVER the public anon key).
-- Leaving RLS disabled lets anyone read your SUPABASE_URL + anon key and
-- alter/delete rows directly over PostgREST.
-- ============================================================================
alter table public.entries enable row level security;
alter table public.schedule enable row level security;

revoke all on public.entries from anon, authenticated;
revoke all on public.schedule from anon, authenticated;
