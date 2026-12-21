{#- Batch-level incremental logic for the fact tables (decision 016).

    A batch is "changed" when any order-batched raw table has a row loaded after the newest
    load this fact table was built from (_source_loaded_at). The pre-hook deletes changed
    batches; the model then inserts every batch that is not in the table. So a reload replaces
    the batch even when it now has fewer rows or none at all (e.g. all moved to quarantine).

    Reference tables (products, sellers, ...) are not batched by day: when they change, the
    pipeline runs dbt with --full-refresh. -#}

{% macro source_loaded_at() -%}
    (
        select max(_loaded_at) from (
            {%- for t in ['orders', 'order_items', 'order_payments', 'order_reviews', 'customers'] %}
            select max(_loaded_at) as _loaded_at from {{ source('raw', t) }}
            {%- if not loop.last %} union all{% endif %}
            {%- endfor %}
        )
    )
{%- endmacro %}

{% macro changed_batches() -%}
    (
        {%- for t in ['orders', 'order_items', 'order_payments', 'order_reviews', 'customers'] %}
        select _batch_id from {{ source('raw', t) }}
        where _loaded_at > (select coalesce(max(_source_loaded_at), timestamp '1900-01-01') from {{ this }})
        {%- if not loop.last %} union{% endif %}
        {%- endfor %}
    )
{%- endmacro %}

{% macro delete_changed_batches() -%}
    {%- if is_incremental() -%}
        delete from {{ this }} where _batch_id in {{ changed_batches() }}
    {%- else -%}
        select 1
    {%- endif -%}
{%- endmacro %}
