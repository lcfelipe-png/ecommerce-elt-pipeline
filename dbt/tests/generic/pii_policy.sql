{#-
    Model-level test: the built table follows the PII policy in its YAML (macros/pii.sql).
    One row per violated column. hash = 64 hex chars; truncate = at most pii_length chars;
    round = no more than pii_digits decimals; drop = the column is absent.
-#}
{% test pii_policy(model) %}
    {%- set checks = [] -%}
    {%- if execute -%}
        {%- set nodes = graph.nodes.values() | selectattr('resource_type', 'equalto', 'model')
            | selectattr('alias', 'equalto', model.identifier)
            | selectattr('schema', 'equalto', model.schema) | list -%}
        {%- set policy = pii_policy_of(nodes[0]) -%}
        {%- if not policy -%}
            {{ exceptions.raise_compiler_error(
                model.identifier ~ ": pii_policy test on a model with no pii columns"
            ) }}
        {%- endif -%}
        {%- set present = adapter.get_columns_in_relation(model) | map(attribute='name')
            | map('lower') | list -%}
        {%- for rule in policy -%}
            {%- set c = rule.name -%}
            {%- if rule.strategy == 'drop' -%}
                {%- if c | lower in present -%}
                    {%- do checks.append("select '" ~ c ~ "' as column_name, 'drop' as strategy, "
                        ~ "1 as violations") -%}
                {%- endif -%}
            {%- else -%}
                {%- if rule.strategy == 'hash' -%}
                    {%- set bad = "not regexp_full_match(" ~ c ~ ", '[0-9a-f]{64}')" -%}
                {%- elif rule.strategy == 'truncate' -%}
                    {%- set bad = "length(cast(" ~ c ~ " as varchar)) > " ~ rule.length -%}
                {%- else -%}
                    {%- set bad = c ~ " <> round(" ~ c ~ ", " ~ rule.digits ~ ")" -%}
                {%- endif -%}
                {%- do checks.append("select '" ~ c ~ "' as column_name, '" ~ rule.strategy
                    ~ "' as strategy, count(*) as violations from " ~ model
                    ~ " where " ~ bad ~ " having count(*) > 0") -%}
            {%- endif -%}
        {%- endfor -%}
    {%- endif -%}
    {%- if checks %}
        {{ checks | join('\nunion all\n') }}
    {%- else %}
        select null as column_name where false
    {%- endif %}
{% endtest %}
