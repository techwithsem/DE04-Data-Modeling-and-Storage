-- 04_health.sql: the improvement beyond the brief.
-- one view that answers "can i trust this morning's numbers?" in a few lines,
-- before anyone opens a report. run:  select * from reporting.health;
--
-- status meanings:
--   ok       nothing to do
--   warning  look at it today, the numbers are still usable
--   problem  do not use the reports until this is fixed

\set ON_ERROR_STOP on
-- this runs as the loader role, which owns the reporting tables.
set role reporting_loader;
set search_path to reporting;

-- this view lists the health items; the small parts first pick the latest run, the two latest successful runs and the first successful run.
create or replace view health as
with last_run as (
    select * from refresh_log order by run_id desc limit 1
),
last_ok as (
    select * from refresh_log where status = 'succeeded' order by run_id desc limit 1
),
prev_ok as (
    select * from refresh_log where status = 'succeeded' order by run_id desc offset 1 limit 1
),
first_ok as (
    select * from refresh_log where status = 'succeeded' order by run_id limit 1
)
-- this row says whether the last refresh worked.
select 1 as sort_order,
       'last refresh' as item,
       case when r.status = 'succeeded' then 'ok'
            when r.status = 'running' and r.started_at > now() - interval '2 hours' then 'warning'
            when r.status = 'skipped' then 'warning'
            else 'problem' end as status,
       format('run %s %s, started %s', r.run_id,
              case when r.status = 'running' and r.started_at <= now() - interval '2 hours'
                   then 'never finished (failed or stuck)' else r.status end,
              to_char(r.started_at, 'YYYY-MM-DD HH24:MI')) as detail
from last_run r
union all
-- this row says whether the numbers are from the last 26 hours.
select 2, 'numbers last updated',
       case when o.finished_at > now() - interval '26 hours' then 'ok' else 'problem' end,
       coalesce(format('%s (%s hours ago), data up to %s, %s encounters',
                       to_char(o.finished_at, 'YYYY-MM-DD HH24:MI'),
                       round(extract(epoch from now() - o.finished_at) / 3600),
                       o.data_up_to, o.encounters),
                'no refresh has ever succeeded')
from (select 1) one
left join last_ok o on true
union all
-- these rows warn when a known data problem grew by more than 20 percent since the refresh before,
-- or by more than 50 percent since the first refresh, so a problem that creeps up slowly is also caught.
select 3, 'check: ' || c.check_name,
       case when p.rows_found is not null and c.rows_found > p.rows_found * 1.2 + 10 then 'warning'
            when f.rows_found is not null and c.rows_found > f.rows_found * 1.5 + 10 then 'warning'
            else 'ok' end,
       format('%s rows (previous run %s, first run %s)', c.rows_found,
              coalesce(p.rows_found::text, '-'), coalesce(f.rows_found::text, '-'))
from dq_check c
join last_ok o on o.run_id = c.run_id
left join prev_ok po on true
left join dq_check p on p.run_id = po.run_id and p.check_name = c.check_name
left join first_ok fo on fo.run_id <> o.run_id
left join dq_check f on f.run_id = fo.run_id and f.check_name = c.check_name
order by 1, 2;

-- this switches back from the loader role.
reset role;
