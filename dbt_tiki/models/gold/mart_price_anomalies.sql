-- Gold Mart: Pricing & discount anomaly radar (extreme discount > 65% or category z-score > 2.5).
with latest as (
    select
        *,
        row_number() over (partition by product_id order by snapshot_date desc) as _rn
    from {{ ref('fct_product_daily') }}
),
cat_stats as (
    select
        category_id,
        avg(computed_discount_pct) as cat_avg_disc,
        stddev_samp(computed_discount_pct) as cat_std_disc
    from latest
    where _rn = 1
    group by category_id
)
select
    f.product_id,
    p.product_name,
    c.category_name,
    s.seller_name,
    f.price,
    f.original_price,
    f.computed_discount_pct,
    round((f.computed_discount_pct - cs.cat_avg_disc) / nullif(cs.cat_std_disc, 0), 2) as discount_zscore,
    f.quantity_sold,
    f.rating_average,
    case
        when f.computed_discount_pct >= 65 then 'extreme_discount_>=65pct'
        when (f.computed_discount_pct - cs.cat_avg_disc) / nullif(cs.cat_std_disc, 0) >= 2.5
        then 'category_discount_outlier'
        else 'normal'
    end as anomaly_flag
from latest f
join cat_stats cs on f.category_id = cs.category_id
join {{ ref('dim_product') }} p on f.product_id = p.product_id and p.is_current
join {{ ref('dim_category') }} c on f.category_id = c.category_id
join {{ ref('dim_seller') }} s on f.seller_id = s.seller_id
where f._rn = 1
  and (
      f.computed_discount_pct >= 65
      or (f.computed_discount_pct - cs.cat_avg_disc) / nullif(cs.cat_std_disc, 0) >= 2.5
  )
order by f.computed_discount_pct desc
