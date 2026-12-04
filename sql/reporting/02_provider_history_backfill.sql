-- 02_provider_history_backfill.sql: run once, when dim_provider is still empty.
-- it rebuilds as much department history as the clinical data can prove.
--
-- what we know:
--   * providers.department_id only holds where each provider works today.
--   * encounters.department_id records where each visit happened, but only from
--     2025-07-01 (the system upgrade). before that it is empty.
-- so from 2025-07-01 we can see moves in the encounter data. before that date we have
-- no evidence at all, and we assume the provider was where we first see them after it.

\set ON_ERROR_STOP on
set role reporting_loader;
set search_path to reporting;

begin;

-- stop if it has already been run, so history is never loaded twice
do $$
begin
  if exists (select 1 from reporting.dim_provider) then
    raise exception 'dim_provider already has rows, the backfill only runs once';
  end if;
end $$;

-- the day the upgrade started recording departments on encounters
create temp table upgrade as
select min(admission_date) as upgrade_date
from clinical.encounters
where department_id is not null;

-- every department a provider has worked in. old departments come from encounters,
-- the current one comes from the providers table. last_day says when we last saw them there.
create temp table provider_depts as
select e.provider_id, e.department_id, max(e.admission_date) as last_day
from clinical.encounters e
join clinical.providers p on p.provider_id = e.provider_id
where e.department_id is not null
  and e.department_id <> p.department_id
group by e.provider_id, e.department_id
union all
select provider_id, department_id, date '9999-12-30' as last_day
from clinical.providers;

-- put each provider's departments in order. a period starts the day after the previous
-- department was last seen, and ends the day after this one was last seen.
create temp table periods as
select d.provider_id,
       d.department_id,
       coalesce(lag(d.last_day) over w + 1, date '1900-01-01') as period_start,
       case when d.last_day = date '9999-12-30' then date '9999-12-31' else d.last_day + 1 end as period_end
from provider_depts d
window w as (partition by d.provider_id order by d.last_day);

-- split each period at the upgrade date: before it is assumed, after it is recorded
insert into dim_provider (provider_id, full_name, specialty_id, department_id,
                          valid_from, valid_to, is_current, history_source)
-- part before the upgrade (assumed)
select pr.provider_id, pr.full_name, pr.specialty_id, pe.department_id,
       greatest(pe.period_start, coalesce(pr.hired_at, pe.period_start)),
       least(pe.period_end, u.upgrade_date),
       false,
       'assumed'
from periods pe
join clinical.providers pr on pr.provider_id = pe.provider_id
cross join upgrade u
where pe.period_start < u.upgrade_date
  and coalesce(pr.hired_at, pe.period_start) < u.upgrade_date
union all
-- part from the upgrade onwards (recorded)
select pr.provider_id, pr.full_name, pr.specialty_id, pe.department_id,
       greatest(pe.period_start, u.upgrade_date, coalesce(pr.hired_at, u.upgrade_date)),
       pe.period_end,
       pe.period_end = date '9999-12-31',
       'recorded'
from periods pe
join clinical.providers pr on pr.provider_id = pe.provider_id
cross join upgrade u
where pe.period_end > u.upgrade_date;

commit;

-- show what was rebuilt
select history_source, count(*) as rows, count(distinct provider_id) as providers
from dim_provider group by history_source order by 1;

reset role;
