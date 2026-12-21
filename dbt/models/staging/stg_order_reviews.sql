select
    {{ clean_text('review_id') }} as review_id,
    {{ clean_text('order_id') }} as order_id,
    {{ parse_integer('review_score') }} as review_score,
    {{ clean_text('review_comment_title') }} as review_comment_title,
    {{ clean_text('review_comment_message') }} as review_comment_message,
    {{ clean_text('review_comment_message') }} is not null as has_comment,
    {{ parse_timestamp('review_creation_date') }} as review_created_at,
    {{ parse_timestamp('review_answer_timestamp') }} as review_answered_at,
    {{ parse_errors([
        ['review_score', parse_integer('review_score')],
        ['review_creation_date', parse_timestamp('review_creation_date')],
        ['review_answer_timestamp', parse_timestamp('review_answer_timestamp')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'order_reviews') }}
