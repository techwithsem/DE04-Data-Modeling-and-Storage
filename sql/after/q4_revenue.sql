-- q4 after: revenue (billed charges) and money collected, by specialty by month.
-- bills that match no encounter are kept so totals still add up: their specialty is empty
-- and matched_to_visit is false, so they can be filtered with a plain yes/no column.
select s.specialty_name,
       a.specialty_id <> 0 as matched_to_visit,
       a.month,
       a.bills,
       a.revenue,
       a.collected
from reporting.agg_revenue_month a
left join reporting.dim_specialty s on s.specialty_id = a.specialty_id
order by matched_to_visit desc, s.specialty_name, a.month;
