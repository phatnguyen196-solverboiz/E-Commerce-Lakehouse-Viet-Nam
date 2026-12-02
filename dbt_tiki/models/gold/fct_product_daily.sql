-- Gold Fact: Daily SKU pricing, discount, sales velocity & estimated cumulative GMV.
select
    md5(cast(product_id as varchar) || '|' || cast(snapshot_date as varchar)) as product_daily_sk,
    product_id,
    category_id,
    seller_id,
    snapshot_date,
    price,
    original_price,
    list_price,
    discount,
    discount_rate,
    computed_discount_pct,
    rating_average,
    review_count,
    quantity_sold,
    est_cumulative_gmv_vnd,
    inventory_status
from {{ ref('stg_products') }}
