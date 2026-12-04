-- q4 after: revenue (billed charges) and money collected, by specialty by month.
-- bills that match no encounter are shown as their own line so totals still add up.
select coalesce(s.specialty_name, 'No matching visit') as specialty_name,
       a.month, a.bills, a.revenue, a.collected
from reporting.agg_revenue_month a
left join reporting.dim_specialty s on s.specialty_id = a.specialty_id
order by specialty_name, a.month;
