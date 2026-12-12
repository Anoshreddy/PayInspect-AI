-- PayInspect AI baseline schema. The application uses SQLAlchemy metadata for local startup;
-- this migration is the version-controlled PostgreSQL equivalent.
create schema if not exists store;
create table if not exists runs (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists evidence (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists findings (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists ai_calls (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists store.carts (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists store.orders (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists store.payment_attempts (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists store.products (id varchar(120) primary key, payload jsonb not null, created_at timestamptz not null default now());
create table if not exists store.bug_configuration (id varchar(20) primary key, name varchar(100) not null, description text not null, severity varchar(20) not null, enabled boolean not null default false, updated_at timestamptz not null default now());
