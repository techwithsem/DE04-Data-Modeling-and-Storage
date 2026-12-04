-- q3 before: readmission rate by specialty, using the brief's definition on the raw tables:
-- a discharge followed by a new encounter for the same patient 1 to 30 days later
-- (the same day window as the reporting layer, see adr-006 hole 5).
-- this first part marks each discharge once, so the readmission rule is written in one place.
with discharges as (
    select e.specialty_id,
           exists (
               select 1
               from encounters nxt
               where nxt.patient_id = e.patient_id
                 and nxt.admission_date >  e.discharge_date
                 and nxt.admission_date <= e.discharge_date + 30
           ) as readmitted
    from encounters e
    where e.discharge_date is not null
)
-- this part adds the marks up per specialty and works out the rate.
select s.specialty_name,
       count(*)                                                as discharges,
       count(*) filter (where d.readmitted)                    as readmissions,
       round(100.0 * count(*) filter (where d.readmitted) / count(*), 1) as readmission_rate_pct
from discharges d
join specialties s on s.specialty_id = d.specialty_id
group by s.specialty_name
order by readmission_rate_pct desc;
