{#- Fails for every value of the column that also appears in `to`.`field` (e.g. an original
    identifier leaking into a masked column). -#}
{% test not_in_relation(model, column_name, to, field) %}
    select m.{{ column_name }}
    from {{ model }} as m
    inner join {{ to }} as t
        on cast(m.{{ column_name }} as varchar) = cast(t.{{ field }} as varchar)
{% endtest %}
