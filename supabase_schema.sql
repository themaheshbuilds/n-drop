-- Run this in your Supabase SQL Editor to create the tables for Daily News

create table if not exists public.entries (
  id text primary key,
  title text not null,
  topic text not null default 'General',
  description text default '',
  link text default '',
  date text not null,
  slot text not null default 'Morning',
  created_at bigint not null default 0
);

create table if not exists public.schedule (
  date text primary key,
  morning boolean not null default false,
  evening boolean not null default false
);
