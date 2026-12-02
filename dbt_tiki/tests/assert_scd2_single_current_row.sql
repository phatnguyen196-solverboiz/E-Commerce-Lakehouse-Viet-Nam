-- SCD Type 2 invariant: every product_id must have at most ONE current row (`is_current = true`).
select
    product_id,
    count(*) as current_rows
from {{ ref('dim_product') }}
where is_current
group by product_id
having count(*) <> 1
