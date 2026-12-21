-- The rule catalog (macros/quality_rules.sql) as a table, for reports and the dashboard.
{% set rules = quality_rules() %}
select *
from (
    values
        {%- for id, r in rules.items() %}
            (
                '{{ id }}',
                '{{ r.entity }}',
                '{{ r.severity }}',
                '{{ r.description | replace("'", "''") }}'
            )
            {%- if not loop.last %},{% endif %}
        {%- endfor %}
) as t (rule_id, entity, severity, description)
