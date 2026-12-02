{% snapshot snap_product_price %}

{{
    config(
      target_schema='snapshots',
      unique_key='product_id',
      strategy='check',
      check_cols=['price', 'original_price', 'discount_rate', 'rating_average', 'quantity_sold', 'inventory_status'],
      invalidate_hard_deletes=True
    )
}}

with latest as (
    select
        *,
        row_number() over (partition by product_id order by snapshot_date desc, ingested_at desc) as _rn
    from {{ ref('stg_products') }}
)
select
    product_id,
    sku,
    product_name,
    category_id,
    category_slug,
    brand_name,
    seller_id,
    price,
    original_price,
    discount_rate,
    rating_average,
    review_count,
    quantity_sold,
    inventory_status,
    snapshot_date
from latest
where _rn = 1

{% endsnapshot %}
