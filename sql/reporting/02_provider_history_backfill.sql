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
-- this runs as the loader role, which can only read clinical, and works in the reporting schema.
set role reporting_loader;
set search_path to reporting;

-- this does the whole backfill in one transaction, so it either fully happens or not at all.
begin;

-- this stops if the backfill has already run, so history is never loaded twice.
do $$
begin
  if exists (select 1 from reporting.dim_provider) then
    raise exception 'dim_provider already has rows, the backfill only runs once';
  end if;
end $$;

-- this finds the day the upgrade started recording departments on encounters.
create temp table upgrade as
select min(admission_date) as upgrade_date
from clinical.encounters
where department_id is not null;

-- this lists every department each provider has worked in, with the last day we saw them there.
-- old departments come from encounters, and the current one comes from the providers table.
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

-- this puts each provider's departments in date order and turns them into periods.
-- a period starts the day after the previous department was last seen, and ends the day after this one was last seen.
create temp table periods as
select d.provider_id,
       d.department_id,
       coalesce(lag(d.last_day) over w + 1, date '1900-01-01') as period_start,
       case when d.last_day = date '9999-12-30' then date '9999-12-31' else d.last_day + 1 end as period_end
from provider_depts d
window w as (partition by d.provider_id order by d.last_day);

-- this saves the periods, split at the upgrade date, because before it we only assume and after it we have records.
insert into dim_provider (provider_id, full_name, specialty_id, department_id,
                          valid_from, valid_to, is_current, history_source)
-- this part covers the time before the upgrade, which is assumed.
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
-- this part covers the time from the upgrade onwards, which is recorded.
select pr.provider_id, pr.full_name, pr.specialty_id, pe.department_id,
       greatest(pe.period_start, u.upgrade_date, coalesce(pr.hired_at, u.upgrade_date)),
       pe.period_end,
       pe.period_end = date '9999-12-31',
       'recorded'
from periods pe
join clinical.providers pr on pr.provider_id = pe.provider_id
cross join upgrade u
where pe.period_end > u.upgrade_date;

-- this saves the rebuilt history.
commit;

-- this shows how many rows of each kind were rebuilt.
select history_source, count(*) as rows, count(distinct provider_id) as providers
from dim_provider group by history_source order by 1;

-- this switches back from the loader role.
reset role;
