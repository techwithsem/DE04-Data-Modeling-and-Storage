-- 03_refresh.sql: the nightly refresh. reads clinical, rebuilds reporting.
--
-- how it stays safe:
--   * one refresh at a time: a lock is taken first. a second refresh that starts while
--     one is running writes 'skipped' to the log and stops. a late report is better than a wrong one.
--   * all or nothing: everything happens in one transaction. if anything fails, nothing
--     changes and reports keep showing last night's numbers.
--   * safe to run twice: facts and summary tables are emptied and rebuilt, so a second run
--     gives the same result. provider history is never emptied; it only gets new rows
--     when a provider's department really changes.
--   * the loader role can only read clinical, so this script cannot change it.

\set ON_ERROR_STOP on
-- this runs everything as the loader role, which can only read clinical, and works in the reporting schema.
set role reporting_loader;
set search_path to reporting;
-- this names the session so refresh.py can find and stop it if it hangs.
set application_name = 'reporting_refresh';
-- this stops any single step that runs longer than an hour, which rolls the whole refresh back.
set statement_timeout = '60min';

-- 1. this takes the refresh lock, and if another refresh holds it, logs 'skipped' and stops.
select pg_try_advisory_lock(4242) as got_lock \gset
\if :got_lock
\else
  insert into refresh_log (status, finished_at, message)
  values ('skipped', now(), 'another refresh was already running');
  \echo 'another refresh is already running, this one stops here'
  \quit
\endif

-- this writes 'running' to the log first, so a refresh that dies halfway can be seen; refresh.py marks it 'failed'.
insert into refresh_log (status) values ('running') returning run_id \gset

-- this starts one transaction, so readers see either all of tonight's changes or none of them.
begin;

-- 2. this keeps the specialty list up to date, adding new ones and correcting changed names.
insert into dim_specialty (specialty_id, specialty_name)
select specialty_id, trim(specialty_name) from clinical.specialties
on conflict (specialty_id) do update set specialty_name = excluded.specialty_name;

-- this keeps the department list up to date in the same way.
insert into dim_department (department_id, department_name, hospital_id, hospital_name)
select department_id, trim(department_name), hospital_id, trim(hospital_name) from clinical.departments
on conflict (department_id) do update
set department_name = excluded.department_name,
    hospital_id     = excluded.hospital_id,
    hospital_name   = excluded.hospital_name;

-- 3. this closes the current history row of every provider whose department or specialty has changed.
update dim_provider d
set valid_to = current_date, is_current = false
from clinical.providers p
where p.provider_id = d.provider_id
  and d.is_current
  and (p.department_id is distinct from d.department_id
       or p.specialty_id is distinct from d.specialty_id);

-- this opens a new current row for those providers, and a first row for any brand new provider.
insert into dim_provider (provider_id, full_name, specialty_id, department_id, valid_from, history_source)
select p.provider_id, p.full_name, p.specialty_id, p.department_id,
       case when exists (select 1 from dim_provider o where o.provider_id = p.provider_id)
            then current_date                              -- a move found tonight starts today.
            else coalesce(p.hired_at, date '1900-01-01')   -- a new provider starts on their hire date.
       end,
       'refresh'
from clinical.providers p
where not exists (select 1 from dim_provider d where d.provider_id = p.provider_id and d.is_current);

-- this corrects a changed name on the current row only, because names do not need history.
update dim_provider d
set full_name = p.full_name
from clinical.providers p
where p.provider_id = d.provider_id and d.is_current and d.full_name is distinct from p.full_name;

-- 4. this empties every table that is rebuilt from scratch each night; provider history is not touched.
truncate patient_map, dim_diagnosis_code, dim_procedure_code,
         fact_encounter, encounter_diagnosis, encounter_procedure, fact_billing,
         agg_volume_month, agg_dx_px_pair, agg_readmission_month, agg_revenue_month;

-- 5. this gives patients registered twice (same name, birth date, city, region and registration date) one master id, the lowest of their ids.
insert into patient_map (patient_id, master_patient_id)
select patient_id,
       min(patient_id) over (partition by lower(trim(first_name)), lower(trim(last_name)),
                                          date_of_birth, city, region, registered_at)
from clinical.patients;

-- 6. this builds the diagnosis code list, with every icd-10 code written the same way.
insert into dim_diagnosis_code (icd10_code, description)
select clean_icd10(icd10_code), min(icd10_description)
from clinical.diagnoses
where icd10_code is not null
group by clean_icd10(icd10_code);

-- this builds the procedure code list.
insert into dim_procedure_code (cpt_code, description)
select trim(cpt_code), min(cpt_description)
from clinical.procedures
where cpt_code is not null
group by trim(cpt_code);

-- 7. this lists every encounter, notes whether it has a diagnosis or a bill, and numbers rows that repeat an earlier encounter.
create temp table enc on commit drop as
-- the clinical tables have no index on encounter_id, so each one is read once and joined, instead of being searched once per encounter.
select e.*,
       d.encounter_id is not null as has_diagnosis,
       b.encounter_id is not null as has_bill,
       row_number() over (partition by e.patient_id, e.provider_id, e.visit_type,
                                       e.admission_date, e.discharge_date
                          order by e.encounter_id) as copy_number
from clinical.encounters e
left join (select distinct encounter_id from clinical.diagnoses) d on d.encounter_id = e.encounter_id
left join (select distinct encounter_id from clinical.billing)   b on b.encounter_id = e.encounter_id;

-- this keeps only real encounters (a copy with no diagnosis and no bill is dropped) and cleans each one.
-- specialty comes from the provider, because the copy on the encounter has entry errors; the copy is used only when the provider is unknown.
-- department is the one recorded on the encounter, or before the upgrade the provider's department on that date from the history table.
-- a discharge date before the admission date cannot be right, so it is left empty.
create temp table enc_clean on commit drop as
select e.encounter_id,
       e.patient_id,
       coalesce(m.master_patient_id, e.patient_id)        as master_patient_id,
       e.provider_id,
       dp.provider_key,
       coalesce(dp.specialty_id, e.specialty_id)          as specialty_id,
       coalesce(e.department_id, dp.department_id)        as department_id,
       case when e.department_id is not null then 'recorded'
            when dp.department_id is not null then 'provider history'
            else 'unknown' end                            as department_source,
       e.visit_type,
       e.admission_date,
       date_trunc('month', e.admission_date)::date        as admission_month,
       case when e.discharge_date >= e.admission_date then e.discharge_date end as discharge_date,
       e.discharge_disposition,
       e.has_diagnosis,
       e.has_bill
from enc e
left join patient_map m on m.patient_id = e.patient_id
left join dim_provider dp
       on dp.provider_id = e.provider_id
      and e.admission_date >= dp.valid_from
      and e.admission_date <  dp.valid_to
where not (e.copy_number > 1 and not e.has_diagnosis and not e.has_bill);

-- this index makes the "did the patient come back within 30 days" lookups below fast.
create index on enc_clean (master_patient_id, admission_date);
analyze enc_clean;

-- this finds the last discharge date that has had a full 30 days to be followed up; later discharges wait for a future refresh.
select max(admission_date) - 30 as follow_up_cutoff from enc_clean \gset

-- 8. this fills the encounter table and works out both readmission flags once, so reports do not have to.
insert into fact_encounter
select c.encounter_id, c.patient_id, c.master_patient_id, c.provider_id, c.provider_key,
       c.specialty_id, c.department_id, c.department_source, c.visit_type,
       c.admission_date, c.admission_month, c.discharge_date,
       date_trunc('month', c.discharge_date)::date,
       c.discharge_disposition, c.has_diagnosis, c.has_bill,
       c.is_index,
       c.is_index and exists (
           -- the brief's definition counts any new encounter 1 to 30 days after the discharge.
           select 1 from enc_clean n
           where n.master_patient_id = c.master_patient_id
             and n.admission_date >  c.discharge_date
             and n.admission_date <= c.discharge_date + 30),
       c.is_strict,
       c.is_strict and exists (
           -- the stricter definition counts only an inpatient or emergency stay 1 to 30 days later.
           select 1 from enc_clean n
           where n.master_patient_id = c.master_patient_id
             and n.admission_date >  c.discharge_date
             and n.admission_date <= c.discharge_date + 30
             and n.visit_type in ('inpatient', 'emergency'))
from (
    select x.*,
           -- for the brief's definition, any encounter with a real discharge date counts as a discharge.
           (x.discharge_date is not null and x.discharge_date <= :'follow_up_cutoff') as is_index,
           -- for the stricter definition, only inpatient stays count, and not transfers or planned returns.
           (x.discharge_date is not null and x.discharge_date <= :'follow_up_cutoff'
            and x.visit_type = 'inpatient'
            and coalesce(x.discharge_disposition, '') not in ('transferred', 'planned_readmission')) as is_strict
    from enc_clean x
) c;

-- 9. this links each encounter to its cleaned diagnosis codes, one row per encounter and code.
insert into encounter_diagnosis (encounter_id, icd10_code, is_primary)
select d.encounter_id, clean_icd10(d.icd10_code), bool_or(coalesce(d.is_primary, false))
from clinical.diagnoses d
join fact_encounter f on f.encounter_id = d.encounter_id
where d.icd10_code is not null
group by d.encounter_id, clean_icd10(d.icd10_code);

-- this links each encounter to its procedure codes, one row per encounter and code.
insert into encounter_procedure (encounter_id, cpt_code)
select distinct p.encounter_id, trim(p.cpt_code)
from clinical.procedures p
join fact_encounter f on f.encounter_id = p.encounter_id
where p.cpt_code is not null;

-- 10. this loads the bills, drops exact duplicate bills and makes negative charges positive.
-- the negative charges are sign errors: each is the only bill on its encounter and its paid amount matches the positive value.
insert into fact_billing
select b.billing_id, b.encounter_id, f.specialty_id,
       date_trunc('month', b.billed_at)::date,
       abs(b.charge_amount), coalesce(b.paid_amount, 0), b.payer_type, b.payment_status,
       b.charge_amount < 0,
       f.encounter_id is not null
from (
    select b.*, row_number() over (partition by b.encounter_id, b.charge_amount, b.billed_at,
                                                b.payer_type, b.paid_amount, b.payment_status
                                   order by b.billing_id) as copy_number
    from clinical.billing b
) b
left join fact_encounter f on f.encounter_id = b.encounter_id
where b.copy_number = 1;

-- 11. this builds the q1 answer: encounters and distinct patients per specialty, month and visit type, plus an 'all' row.
insert into agg_volume_month
select specialty_id, admission_month, visit_type, count(*), count(distinct master_patient_id)
from fact_encounter group by specialty_id, admission_month, visit_type
union all
select specialty_id, admission_month, 'all', count(*), count(distinct master_patient_id)
from fact_encounter group by specialty_id, admission_month;

-- this builds the q2 answer: how many encounters had each diagnosis and procedure together.
insert into agg_dx_px_pair
select d.icd10_code, p.cpt_code, count(*)
from encounter_diagnosis d
join encounter_procedure p on p.encounter_id = d.encounter_id
group by d.icd10_code, p.cpt_code;

-- this builds the q3 answer: discharges and readmissions per specialty and month, for both definitions.
insert into agg_readmission_month
select specialty_id, discharge_month,
       count(*) filter (where is_index_discharge),
       count(*) filter (where readmitted_30d),
       count(*) filter (where is_index_strict),
       count(*) filter (where readmitted_strict_30d)
from fact_encounter
where discharge_month is not null
group by specialty_id, discharge_month;

-- this builds the q4 answer: bills, revenue and money collected per specialty and month.
insert into agg_revenue_month
select coalesce(specialty_id, 0), billed_month, count(*), sum(charge_amount), sum(paid_amount)
from fact_billing group by coalesce(specialty_id, 0), billed_month;

-- 12. this counts how many rows have each known data problem tonight, for the health check.
insert into dq_check (run_id, check_name, rows_found)
select :run_id, check_name, rows_found from (values
  ('encounters with unknown patient',
     (select count(*) from clinical.encounters e
      where not exists (select 1 from clinical.patients p where p.patient_id = e.patient_id))),
  ('encounters with unknown provider',
     (select count(*) from fact_encounter where provider_key is null)),
  ('copied encounters removed',
     (select count(*) from enc) - (select count(*) from fact_encounter)),
  ('patients registered twice',
     (select count(*) from patient_map where patient_id <> master_patient_id)),
  ('discharge before admission',
     (select count(*) from enc where discharge_date < admission_date)),
  ('encounters never closed (older than 30 days)',
     (select count(*) from enc where discharge_date is null and admission_date <= :'follow_up_cutoff')),
  ('encounter specialty differs from provider',
     (select count(*) from enc e join clinical.providers p on p.provider_id = e.provider_id
      where e.specialty_id <> p.specialty_id)),
  ('encounters without a department since the upgrade',
     (select count(*) from enc where department_id is null and admission_date >= date '2025-07-01')),
  ('duplicate bills removed',
     (select count(*) from clinical.billing) - (select count(*) from fact_billing)),
  ('bills with no matching encounter',
     (select count(*) from fact_billing where not has_encounter)),
  ('negative charges corrected',
     (select count(*) from fact_billing where charge_was_negative)),
  ('diagnosis codes written without the dot',
     (select count(*) from clinical.diagnoses where icd10_code !~ '\.' and length(trim(icd10_code)) > 3)),
  ('provider department changes found tonight',
     (select count(*) from dim_provider where valid_from = current_date and history_source = 'refresh'
        and exists (select 1 from dim_provider o where o.provider_id = dim_provider.provider_id and not o.is_current)))
) as checks (check_name, rows_found);

-- this marks the run as succeeded and records how recent the data is.
update refresh_log
set status      = 'succeeded',
    finished_at = clock_timestamp(),
    data_up_to  = (select max(admission_date) from fact_encounter),
    encounters  = (select count(*) from fact_encounter)
where run_id = :run_id;

-- this saves all of tonight's changes at once.
commit;

-- this updates the table statistics, which help the database pick fast plans for the new data.
analyze dim_provider, patient_map, fact_encounter, encounter_diagnosis, encounter_procedure,
        fact_billing, agg_volume_month, agg_dx_px_pair, agg_readmission_month, agg_revenue_month;

-- this releases the refresh lock and shows a one-line summary of the run.
select pg_advisory_unlock(4242) as lock_released \gset
select run_id, status, finished_at - started_at as took, data_up_to, encounters
from refresh_log where run_id = :run_id;
