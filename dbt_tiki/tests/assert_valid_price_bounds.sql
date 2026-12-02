-- Data contract test: no valid product in Gold fact may violate price bounds.
select *
from {{ ref('fct_product_daily') }}
where price <= 0
   or original_price < price
   or computed_discount_pct < 0
   or computed_discount_pct > 100
