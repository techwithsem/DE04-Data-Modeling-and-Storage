-- q2 before: the most common diagnosis and procedure pairs across the network.
-- counts encounters that have both the diagnosis and the procedure.
select d.icd10_code,
       d.icd10_description,
       p.cpt_code,
       p.cpt_description,
       count(distinct d.encounter_id) as encounters_with_pair
from clinical.diagnoses d
join clinical.procedures p on p.encounter_id = d.encounter_id
group by d.icd10_code, d.icd10_description, p.cpt_code, p.cpt_description
order by encounters_with_pair desc;
