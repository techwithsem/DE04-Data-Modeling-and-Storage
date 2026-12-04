-- q2 after: the most common diagnosis and procedure pairs.
-- the number is "encounters that had both", not money and not patients.
select a.icd10_code, d.description as diagnosis,
       a.cpt_code,   p.description as procedure,
       a.encounters  as encounters_with_both
from reporting.agg_dx_px_pair a
join reporting.dim_diagnosis_code d on d.icd10_code = a.icd10_code
join reporting.dim_procedure_code p on p.cpt_code   = a.cpt_code
order by a.encounters desc;
