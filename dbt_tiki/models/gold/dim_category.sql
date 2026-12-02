-- Gold Dimension: E-Commerce Categories
select
    category_id,
    any_value(category_slug) as category_slug,
    any_value(category_name) as category_name,
    count(distinct product_id) as total_skus
from {{ ref('stg_products') }}
group by category_id
