-- q4 before: revenue (billed charges) by specialty by month.
-- billing has no specialty, so it goes through the encounter.
select s.specialty_name,
       date_trunc('month', b.billed_at)::date as month,
       sum(b.charge_amount) as revenue,
       sum(b.paid_amount)   as collected
from clinical.billing b
join clinical.encounters e  on e.encounter_id = b.encounter_id
join clinical.specialties s on s.specialty_id = e.specialty_id
group by s.specialty_name, date_trunc('month', b.billed_at)
order by s.specialty_name, month;
