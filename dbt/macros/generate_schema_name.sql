{#- Use the custom schema name as is (staging, intermediate, marts) instead of dbt's default
    "<target schema>_<custom schema>", so tables are easy to find: staging.stg_orders. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name is not none else target.schema }}
{%- endmacro %}
