-- 01_schema.sql: creates the reporting layer. safe to run more than once.
-- the reporting layer lives in its own schema called "reporting".
-- it only ever reads from the "clinical" schema and never changes it.

\set ON_ERROR_STOP on

-- two roles: the loader can read clinical and write reporting, the reader can only read reporting.
-- the loader has no right to change clinical, so the refresh cannot touch it even by mistake.
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'reporting_loader') then
    create role reporting_loader nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'report_reader') then
    create role report_reader nologin;
  end if;
end $$;

grant usage on schema clinical to reporting_loader;
grant select on all tables in schema clinical to reporting_loader;

create schema if not exists reporting authorization reporting_loader;
grant usage on schema reporting to report_reader;
alter default privileges for role reporting_loader in schema reporting grant select on tables to report_reader;

-- everything below is created by the loader, so the loader owns it
set role reporting_loader;
set search_path to reporting;

-- icd-10 codes arrive as "I50.9", "I509" or " i50.9 ". this writes them all as "I50.9".
create or replace function clean_icd10(code text) returns text
language sql immutable as $$
  select case when length(c) > 3 then left(c, 3) || '.' || substr(c, 4) else c end
  from (select upper(replace(trim(code), '.', '')) as c) x
$$;

-- ---------- dimensions (the "who, what, where" lookups) ----------

create table if not exists dim_specialty (
    specialty_id    integer primary key,
    specialty_name  text not null
);

create table if not exists dim_department (
    department_id    integer primary key,
    department_name  text not null,
    hospital_id      integer not null,
    hospital_name    text not null
);

-- one row per provider per period. when a provider moves department, the old row is
-- closed (valid_to is set) and a new row is opened. valid_to is the first day the row
-- no longer applies.
create table if not exists dim_provider (
    provider_key    serial primary key,
    provider_id     integer not null,
    full_name       text,
    specialty_id    integer,
    department_id   integer,
    valid_from      date not null,
    valid_to        date not null default '9999-12-31',
    is_current      boolean not null default true,
    -- how we know this row: 'recorded' = seen in encounter data, 'assumed' = before the
    -- july 2025 upgrade there is no evidence, 'refresh' = found by a nightly refresh
    history_source  text not null
);
-- a provider can only have one current row
create unique index if not exists dim_provider_one_current on dim_provider (provider_id) where is_current;
create index if not exists dim_provider_lookup on dim_provider (provider_id, valid_from);

-- the same patient registered twice gets one master id, so they are counted once
create table if not exists patient_map (
    patient_id         integer primary key,
    master_patient_id  integer not null
);

create table if not exists dim_diagnosis_code (
    icd10_code   text primary key,   -- cleaned, always written like "I50.9"
    description  text
);

create table if not exists dim_procedure_code (
    cpt_code     text primary key,
    description  text
);

-- ---------- facts (the events) ----------

-- grain: one row is one real encounter (a visit or a stay). copies are removed.
create table if not exists fact_encounter (
    encounter_id           integer primary key,
    patient_id             integer not null,
    master_patient_id      integer not null,
    provider_id            integer,
    provider_key           integer,          -- the provider's row that was valid on the admission date
    specialty_id           integer not null,
    department_id          integer,
    department_source      text not null,    -- 'recorded', 'provider history' or 'unknown'
    visit_type             text not null,
    admission_date         date not null,
    admission_month        date not null,
    discharge_date         date,             -- empty if never closed or before the admission
    discharge_month        date,
    discharge_disposition  text,
    has_diagnosis          boolean not null,
    has_bill               boolean not null,
    -- readmission, the brief's definition: any discharge, then any new encounter 1 to 30 days later
    is_index_discharge     boolean not null,
    readmitted_30d         boolean not null,
    -- readmission, the stricter definition we recommend (see the decision notes)
    is_index_strict        boolean not null,
    readmitted_strict_30d  boolean not null
);
create index if not exists fact_encounter_spec_month on fact_encounter (specialty_id, admission_month);
create index if not exists fact_encounter_patient on fact_encounter (master_patient_id, admission_date);

-- the many-to-many link between encounters and diagnoses (one row per encounter and code)
create table if not exists encounter_diagnosis (
    encounter_id  integer not null,
    icd10_code    text not null,
    is_primary    boolean not null,
    primary key (encounter_id, icd10_code)
);

-- the many-to-many link between encounters and procedures (one row per encounter and code)
create table if not exists encounter_procedure (
    encounter_id  integer not null,
    cpt_code      text not null,
    primary key (encounter_id, cpt_code)
);

-- grain: one row is one bill, after removing exact duplicate bills
create table if not exists fact_billing (
    billing_id           integer primary key,
    encounter_id         integer not null,
    specialty_id         integer,           -- empty when the bill has no matching encounter
    billed_month         date not null,
    charge_amount        numeric(12,2) not null,  -- negative charges were sign errors and are made positive
    paid_amount          numeric(12,2) not null,
    payer_type           text,
    payment_status       text,
    charge_was_negative  boolean not null,
    has_encounter        boolean not null
);
create index if not exists fact_billing_spec_month on fact_billing (specialty_id, billed_month);

-- ---------- ready-made answers, rebuilt by every refresh ----------

-- q1. visit_type 'all' holds the true distinct patients across all visit types,
-- because distinct counts cannot be added up.
create table if not exists agg_volume_month (
    specialty_id       integer not null,
    month              date not null,
    visit_type         text not null,
    encounters         integer not null,
    distinct_patients  integer not null,
    primary key (specialty_id, month, visit_type)
);

-- q2. how many encounters have both this diagnosis and this procedure
create table if not exists agg_dx_px_pair (
    icd10_code  text not null,
    cpt_code    text not null,
    encounters  integer not null,
    primary key (icd10_code, cpt_code)
);

-- q3. counts, not rates, so months and specialties can be added up correctly
create table if not exists agg_readmission_month (
    specialty_id         integer not null,
    discharge_month      date not null,
    index_discharges     integer not null,
    readmissions         integer not null,
    strict_discharges    integer not null,
    strict_readmissions  integer not null,
    primary key (specialty_id, discharge_month)
);

-- q4. specialty_id 0 holds bills that match no encounter
create table if not exists agg_revenue_month (
    specialty_id  integer not null,
    month         date not null,
    bills         integer not null,
    revenue       numeric(14,2) not null,
    collected     numeric(14,2) not null,
    primary key (specialty_id, month)
);

-- ---------- refresh log and data checks (the improvement) ----------

create table if not exists refresh_log (
    run_id         serial primary key,
    started_at     timestamptz not null default now(),
    finished_at    timestamptz,
    status         text not null,      -- 'running', 'succeeded', 'failed' or 'skipped'
    data_up_to     date,               -- latest admission date in the source
    encounters     integer,
    message        text
);

create table if not exists dq_check (
    run_id      integer not null references refresh_log (run_id),
    check_name  text not null,
    rows_found  integer not null,
    primary key (run_id, check_name)
);

reset role;
