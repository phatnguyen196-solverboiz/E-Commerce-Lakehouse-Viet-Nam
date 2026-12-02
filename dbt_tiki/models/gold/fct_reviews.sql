-- Gold Fact: Review-level events joined to date, seller & current product dimensions.
with current_prod as (
    select product_id, category_id
    from {{ ref('dim_product') }}
    where is_current
)
select
    r.review_id,
    r.product_id,
    p.category_id,
    r.seller_id,
    r.review_date,
    r.purchased_date,
    r.days_to_review,
    r.rating,
    r.rating_sentiment,
    r.content_length,
    r.has_text,
    r.has_photo,
    r.thank_count,
    r.comment_count
from {{ ref('stg_reviews') }} r
left join current_prod p on r.product_id = p.product_id
