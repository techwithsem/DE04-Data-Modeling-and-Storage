-- q1 after: encounters and distinct patients per specialty, month and visit type.
-- the row with visit_type 'all' is the true number of different patients that month.
select s.specialty_name, a.month, a.visit_type, a.encounters, a.distinct_patients
from reporting.agg_volume_month a
join reporting.dim_specialty s on s.specialty_id = a.specialty_id
order by s.specialty_name, a.month, a.visit_type;
