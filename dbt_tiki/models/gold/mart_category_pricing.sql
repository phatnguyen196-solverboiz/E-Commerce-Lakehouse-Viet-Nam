-- Gold Mart: Category pricing, discount depth, rating quality & cumulative GMV.
with latest as (
    select
        *,
        row_number() over (partition by product_id order by snapshot_date desc) as _rn
    from {{ ref('fct_product_daily') }}
)
select
    c.category_id,
    c.category_slug,
    c.category_name,
    count(*) as active_skus,
    count(distinct f.seller_id) as active_sellers,
    round(median(f.price))::bigint as median_price_vnd,
    round(avg(f.computed_discount_pct), 2) as avg_discount_pct,
    round(avg(case when f.rating_average > 0 then f.rating_average end), 2) as avg_rating,
    sum(f.quantity_sold)::bigint as total_units_sold,
    round(sum(f.est_cumulative_gmv_vnd) / 1e9, 2) as est_cumulative_gmv_billion_vnd
from latest f
join {{ ref('dim_category') }} c on f.category_id = c.category_id
where f._rn = 1
group by 1, 2, 3
order by est_cumulative_gmv_billion_vnd desc
