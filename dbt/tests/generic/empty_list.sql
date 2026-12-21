{#- Fails for every row where a list column (e.g. _parse_errors) is not empty. -#}
{% test empty_list(model, column_name) %}
    select *
    from {{ model }}
    where len({{ column_name }}) > 0
{% endtest %}
