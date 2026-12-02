-- Idempotency invariant: (product_id, snapshot_date) must be unique in daily fact table.
select
    product_id,
    snapshot_date,
    count(*) as dup_count
from {{ ref('fct_product_daily') }}
group by product_id, snapshot_date
having count(*) > 1
