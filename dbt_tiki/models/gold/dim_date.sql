-- Gold Dimension: Calendar with Vietnam e-commerce double-day sale campaign flags.
with bounds as (
    select
        least(
            coalesce((select min(snapshot_date) from {{ ref('stg_products') }}), date '2020-01-01'),
            coalesce((select min(review_date) from {{ ref('stg_reviews') }}), date '2020-01-01')
        ) as min_dt,
        greatest(
            coalesce((select max(snapshot_date) from {{ ref('stg_products') }}), current_date),
            coalesce((select max(review_date) from {{ ref('stg_reviews') }}), current_date)
        ) as max_dt
),
spine as (
    select cast(d as date) as date_day
    from bounds, generate_series(bounds.min_dt, bounds.max_dt, interval 1 day) t(d)
)
select
    date_day,
    extract(year from date_day)::integer as year,
    extract(quarter from date_day)::integer as quarter,
    extract(month from date_day)::integer as month,
    extract(day from date_day)::integer as day_of_month,
    strftime(date_day, '%Y-%m') as year_month,
    extract(isodow from date_day)::integer as iso_dow,
    extract(isodow from date_day) in (6, 7) as is_weekend,
    (extract(month from date_day) = extract(day from date_day)
     and extract(month from date_day) >= 3) as is_vn_double_day_sale
from spine
