-- q1 indexes only (same query as before, on the indexed copy): encounters and distinct patients per specialty, month and visit type,
-- straight from the clinical tables as they are.
select s.specialty_name,
       date_trunc('month', e.admission_date)::date as month,
       e.visit_type,
       count(*)                     as encounters,
       count(distinct e.patient_id) as distinct_patients
from indexed_copy.encounters e
join indexed_copy.specialties s on s.specialty_id = e.specialty_id
group by s.specialty_name, date_trunc('month', e.admission_date), e.visit_type
order by s.specialty_name, month, e.visit_type;
