-- q2 before: the most common diagnosis and procedure pairs, counting encounters that have both.
-- note: this uses the codes exactly as stored, so "I50.9" and "I509" count as two different
-- diagnoses. that is on purpose: it shows what the raw tables give. the reporting layer
-- cleans the codes first (adr-002), so its numbers are higher for each real pair.
select d.icd10_code,
       d.icd10_description,
       p.cpt_code,
       p.cpt_description,
       count(distinct d.encounter_id) as encounters_with_pair
from diagnoses d
join procedures p on p.encounter_id = d.encounter_id
group by d.icd10_code, d.icd10_description, p.cpt_code, p.cpt_description
order by encounters_with_pair desc;
