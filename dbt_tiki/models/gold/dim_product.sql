-- Gold Dimension (SCD Type 2): Product price & rating history backed by dbt snapshot.
select
    dbt_scd_id as product_sk,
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
    dbt_valid_from as valid_from,
    dbt_valid_to as valid_to,
    dbt_valid_to is null as is_current
from {{ ref('snap_product_price') }}
