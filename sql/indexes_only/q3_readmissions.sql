-- q3 indexes only (same query as before, on the indexed copy): readmission rate by specialty, using the brief's definition word for word:
-- a discharge followed by a new encounter for the same patient within 30 days.
select s.specialty_name,
       count(*) as discharges,
       count(*) filter (where exists (
           select 1
           from indexed_copy.encounters nxt
           where nxt.patient_id = e.patient_id
             and nxt.encounter_id <> e.encounter_id
             and nxt.admission_date >= e.discharge_date
             and nxt.admission_date <= e.discharge_date + 30
       )) as readmissions,
       round(100.0 * count(*) filter (where exists (
           select 1
           from indexed_copy.encounters nxt
           where nxt.patient_id = e.patient_id
             and nxt.encounter_id <> e.encounter_id
             and nxt.admission_date >= e.discharge_date
             and nxt.admission_date <= e.discharge_date + 30
       )) / count(*), 1) as readmission_rate_pct
from indexed_copy.encounters e
join indexed_copy.specialties s on s.specialty_id = e.specialty_id
where e.discharge_date is not null
group by s.specialty_name
order by readmission_rate_pct desc;
