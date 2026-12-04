-- q3 after: readmission rate by specialty, both definitions side by side.
-- rates are worked out from the added-up counts, never by averaging monthly rates.
select s.specialty_name,
       sum(a.index_discharges) as discharges,
       sum(a.readmissions)     as readmissions,
       round(100.0 * sum(a.readmissions) / nullif(sum(a.index_discharges), 0), 1) as rate_brief_pct,
       sum(a.strict_discharges)   as inpatient_discharges,
       sum(a.strict_readmissions) as unplanned_returns,
       round(100.0 * sum(a.strict_readmissions) / nullif(sum(a.strict_discharges), 0), 1) as rate_strict_pct
from reporting.agg_readmission_month a
join reporting.dim_specialty s on s.specialty_id = a.specialty_id
group by s.specialty_name
order by rate_strict_pct desc;
