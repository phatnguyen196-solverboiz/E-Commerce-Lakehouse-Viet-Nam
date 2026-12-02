-- Gold Mart: Seller reliability scorecard combining catalog footprint and review behavior.
with rev_agg as (
    select
        seller_id,
        count(*) as reviews_sampled,
        round(100.0 * avg(case when rating <= 2 then 1.0 else 0.0 end), 2) as negative_review_pct,
        round(100.0 * avg(case when has_photo then 1.0 else 0.0 end), 2) as photo_review_pct,
        round(median(days_to_review), 1) as median_days_to_review
    from {{ ref('fct_reviews') }}
    group by seller_id
)
select
    s.seller_id,
    s.seller_name,
    s.is_tiki_trading,
    s.catalog_skus,
    s.total_units_sold,
    s.avg_catalog_rating,
    coalesce(r.reviews_sampled, 0) as reviews_sampled,
    r.negative_review_pct,
    r.photo_review_pct,
    r.median_days_to_review
from {{ ref('dim_seller') }} s
left join rev_agg r on s.seller_id = r.seller_id
order by s.total_units_sold desc
