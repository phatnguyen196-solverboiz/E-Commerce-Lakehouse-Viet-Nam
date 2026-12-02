-- Gold Dimension: Sellers enriched across both product catalog and historical reviews.
with prod_sellers as (
    select
        seller_id,
        count(distinct product_id) as catalog_skus,
        sum(quantity_sold) as total_units_sold,
        round(avg(rating_average), 2) as avg_catalog_rating
    from (
        select
            *,
            row_number() over (partition by product_id order by snapshot_date desc) as _rn
        from {{ ref('stg_products') }}
    )
    where _rn = 1
    group by seller_id
),
rev_sellers as (
    select
        seller_id,
        any_value(seller_name) as seller_name,
        count(*) as observed_reviews,
        round(avg(rating), 2) as avg_review_rating
    from {{ ref('stg_reviews') }}
    group by seller_id
),
all_ids as (
    select seller_id from prod_sellers
    union
    select seller_id from rev_sellers
)
select
    a.seller_id,
    coalesce(
        r.seller_name,
        case when a.seller_id = 1 then 'Tiki Trading' else 'Seller #' || cast(a.seller_id as varchar) end
    ) as seller_name,
    a.seller_id = 1 as is_tiki_trading,
    coalesce(p.catalog_skus, 0) as catalog_skus,
    coalesce(p.total_units_sold, 0) as total_units_sold,
    p.avg_catalog_rating,
    coalesce(r.observed_reviews, 0) as observed_reviews,
    r.avg_review_rating
from all_ids a
left join prod_sellers p on a.seller_id = p.seller_id
left join rev_sellers r on a.seller_id = r.seller_id
