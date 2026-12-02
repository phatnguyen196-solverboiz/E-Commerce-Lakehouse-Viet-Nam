-- Silver Dead-Letter / Quarantine table: captures Bronze product rows failing data contracts.
with raw as (
    select
        cast(product_id as bigint) as product_id,
        trim(cast(name as varchar)) as product_name,
        cast(category_id as integer) as category_id,
        cast(price as bigint) as price,
        coalesce(cast(original_price as bigint), cast(price as bigint)) as original_price,
        coalesce(cast(rating_average as double), 0.0) as rating_average,
        coalesce(cast(quantity_sold as bigint), 0) as quantity_sold,
        cast(snapshot_date as date) as snapshot_date,
        cast(_ingested_at as timestamp) as ingested_at
    from {{ source('bronze', 'products') }}
),
flagged as (
    select
        *,
        case
            when product_id is null then 'null_product_id'
            when product_name is null or length(product_name) = 0 then 'empty_product_name'
            when price is null or price <= 0 then 'non_positive_price'
            when original_price < price then 'original_price_below_sale_price'
            when rating_average < 0.0 or rating_average > 5.0 then 'rating_out_of_bounds'
            when quantity_sold < 0 then 'negative_quantity_sold'
            else null
        end as quarantine_reason
    from raw
)
select
    product_id,
    product_name,
    category_id,
    price,
    original_price,
    rating_average,
    quantity_sold,
    snapshot_date,
    ingested_at,
    quarantine_reason
from flagged
where quarantine_reason is not null
