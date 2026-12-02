-- Silver: cleaned, typed, deduplicated valid Tiki product snapshots.
-- Contract violations are routed to `quarantine_products` rather than crashing the pipeline.
with raw as (
    select
        cast(product_id as bigint) as product_id,
        nullif(trim(cast(sku as varchar)), '') as sku,
        trim(cast(name as varchar)) as product_name,
        cast(category_id as integer) as category_id,
        cast(category_slug as varchar) as category_slug,
        cast(category_name as varchar) as category_name,
        coalesce(nullif(trim(cast(brand_name as varchar)), ''), 'Unknown') as brand_name,
        coalesce(cast(seller_id as bigint), -1) as seller_id,
        cast(seller_product_id as bigint) as seller_product_id,
        cast(price as bigint) as price,
        coalesce(cast(original_price as bigint), cast(price as bigint)) as original_price,
        coalesce(cast(list_price as bigint), cast(original_price as bigint), cast(price as bigint)) as list_price,
        coalesce(cast(discount as bigint), 0) as discount,
        coalesce(cast(discount_rate as integer), 0) as discount_rate,
        coalesce(cast(rating_average as double), 0.0) as rating_average,
        coalesce(cast(review_count as integer), 0) as review_count,
        coalesce(cast(quantity_sold as bigint), 0) as quantity_sold,
        coalesce(nullif(trim(cast(inventory_status as varchar)), ''), 'unknown') as inventory_status,
        cast(url_path as varchar) as url_path,
        cast(snapshot_date as date) as snapshot_date,
        cast(_ingested_at as timestamp) as ingested_at
    from {{ source('bronze', 'products') }}
),
deduped as (
    select
        *,
        row_number() over (
            partition by product_id, snapshot_date
            order by ingested_at desc, quantity_sold desc, review_count desc
        ) as _rn
    from raw
),
valid as (
    select *
    from deduped
    where _rn = 1
      and product_id is not null
      and product_name is not null
      and length(product_name) > 0
      and price is not null
      and price > 0
      and original_price >= price
      and rating_average >= 0.0
      and rating_average <= 5.0
      and quantity_sold >= 0
)
select
    product_id,
    sku,
    product_name,
    category_id,
    category_slug,
    category_name,
    brand_name,
    seller_id,
    seller_product_id,
    price,
    original_price,
    list_price,
    discount,
    discount_rate,
    round(100.0 * (original_price - price) / nullif(original_price, 0), 2) as computed_discount_pct,
    rating_average,
    review_count,
    quantity_sold,
    cast(price as hugeint) * cast(quantity_sold as hugeint) as est_cumulative_gmv_vnd,
    inventory_status,
    url_path,
    snapshot_date,
    ingested_at
from valid
