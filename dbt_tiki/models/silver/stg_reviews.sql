-- Silver: deduplicated, PII-free historical Tiki reviews (2020-2026).
with raw as (
    select
        cast(review_id as bigint) as review_id,
        cast(product_id as bigint) as product_id,
        coalesce(cast(seller_id as bigint), -1) as seller_id,
        nullif(trim(cast(seller_name as varchar)), '') as seller_name,
        cast(rating as integer) as rating,
        trim(cast(title as varchar)) as title,
        trim(cast(content as varchar)) as content,
        coalesce(cast(thank_count as integer), 0) as thank_count,
        coalesce(cast(comment_count as integer), 0) as comment_count,
        coalesce(cast(has_photo as boolean), false) as has_photo,
        cast(created_at_ts as bigint) as created_at_ts,
        cast(purchased_at_ts as bigint) as purchased_at_ts,
        cast(_ingested_at as timestamp) as ingested_at
    from {{ source('bronze', 'reviews') }}
),
deduped as (
    select
        *,
        row_number() over (
            partition by review_id
            order by ingested_at desc, thank_count desc
        ) as _rn
    from raw
),
cleaned as (
    select
        review_id,
        product_id,
        seller_id,
        coalesce(seller_name, 'Seller #' || cast(seller_id as varchar)) as seller_name,
        rating,
        title,
        content,
        length(coalesce(content, '')) as content_length,
        length(coalesce(content, '')) > 0 as has_text,
        thank_count,
        comment_count,
        has_photo,
        to_timestamp(created_at_ts) as created_at,
        cast(to_timestamp(created_at_ts) as date) as review_date,
        case
            when purchased_at_ts is not null and purchased_at_ts > 0
            then cast(to_timestamp(purchased_at_ts) as date)
            else null
        end as purchased_date,
        case
            when purchased_at_ts is not null and created_at_ts >= purchased_at_ts
            then round((created_at_ts - purchased_at_ts) / 86400.0, 1)
            else null
        end as days_to_review,
        case
            when rating <= 2 then 'negative'
            when rating = 3 then 'neutral'
            else 'positive'
        end as rating_sentiment,
        ingested_at
    from deduped
    where _rn = 1
      and review_id is not null
      and product_id is not null
      and rating between 1 and 5
      and created_at_ts is not null
      and created_at_ts > 1420070400  -- after 2015-01-01
)
select * from cleaned
