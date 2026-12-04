-- q2 indexes only (same query as before, on the indexed copy): the most common diagnosis and procedure pairs across the network.
-- counts encounters that have both the diagnosis and the procedure.
select d.icd10_code,
       d.icd10_description,
       p.cpt_code,
       p.cpt_description,
       count(distinct d.encounter_id) as encounters_with_pair
from indexed_copy.diagnoses d
join indexed_copy.procedures p on p.encounter_id = d.encounter_id
group by d.icd10_code, d.icd10_description, p.cpt_code, p.cpt_description
order by encounters_with_pair desc;
