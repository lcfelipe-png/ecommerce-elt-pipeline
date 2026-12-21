{#-
    Config-driven PII masking (decision 012).

    A model declares, in its YAML, how each sensitive output column is masked:

        columns:
          - name: customer_unique_id
            config: {meta: {pii: hash}}
          - name: zip_code_prefix
            config: {meta: {pii: truncate, pii_length: 3}}
          - name: latitude
            config: {meta: {pii: round, pii_digits: 2}}
          - name: review_comment_message
            config: {meta: {pii: drop}}

    and ends its SQL with `{{ pii_select('final') }}`, where `final` is its last CTE. The
    macro reads the policy from the YAML and emits
    `select * exclude (dropped) replace (masked as col, ...) from final`, so moving the
    policy to another project means copying this file and writing YAML, not SQL.
    The `pii_policy` test (tests/generic/pii_policy.sql) checks the built table follows it.

    The mask expressions dispatch on the adapter; the defaults are DuckDB SQL.
-#}

{#- Salt for pii_hash (env PII_SALT, 16+ chars). Required for real data; synthetic data
    without one gets a fixed, public salt. dbt writes compiled SQL, so the salt also lands
    in dbt/target and dbt/logs (both git-ignored); never publish those folders. -#}
{% macro pii_salt() %}
    {%- set salt = env_var('PII_SALT', '') -%}
    {%- set data_source = env_var('DATA_SOURCE', 'synthetic') -%}
    {%- set placeholder = 'generate-with-make-setup' -%}
    {%- if data_source == 'synthetic' and salt in ('', placeholder) -%}
        {{ return('synthetic-data-not-a-secret') }}
    {%- endif -%}
    {%- if execute and (salt | length < 16 or salt == placeholder) -%}
        {{ exceptions.raise_compiler_error(
            "PII_SALT is empty, the .env.example placeholder or shorter than 16 characters "
            ~ "(DATA_SOURCE=" ~ data_source ~ "). Run `make setup` to generate one in .env."
        ) }}
    {%- endif -%}
    {{ return(salt) }}
{% endmacro %}

{#- The PII policy of a model node: list of {name, strategy, length, digits}. -#}
{% macro pii_policy_of(node) %}
    {%- set policy = [] -%}
    {%- for name, col in node.columns.items() if col.meta.get('pii') -%}
        {%- set strategy = col.meta['pii'] -%}
        {%- if strategy not in ['hash', 'truncate', 'round', 'drop'] -%}
            {{ exceptions.raise_compiler_error(
                node.name ~ "." ~ name ~ ": unknown pii strategy '" ~ strategy
                ~ "' (use hash, truncate, round or drop)"
            ) }}
        {%- endif -%}
        {%- do policy.append({
            'name': name,
            'strategy': strategy,
            'length': col.meta.get('pii_length', 3),
            'digits': col.meta.get('pii_digits', 2),
        }) -%}
    {%- endfor -%}
    {{ return(policy) }}
{% endmacro %}

{% macro pii_mask(column, rule) %}
    {%- if rule.strategy == 'hash' -%}
        {{ return(pii_hash(column)) }}
    {%- elif rule.strategy == 'truncate' -%}
        {{ return(pii_truncate(column, rule.length)) }}
    {%- elif rule.strategy == 'round' -%}
        {{ return(pii_round(column, rule.digits)) }}
    {%- endif -%}
{% endmacro %}

{#- Final select of a model with its YAML PII policy applied to `relation` (usually a CTE). -#}
{% macro pii_select(relation) %}
    {%- set policy = pii_policy_of(model) -%}
    {%- set dropped = policy | selectattr('strategy', 'equalto', 'drop') | map(attribute='name')
        | list -%}
    {%- set masked = policy | rejectattr('strategy', 'equalto', 'drop') | list -%}
    select
        *
        {%- if dropped %}
            exclude ({{ dropped | join(', ') }})
        {%- endif %}
        {%- if masked %}
            replace (
                {%- for rule in masked %}
                    {{ pii_mask(rule.name, rule) }} as {{ rule.name }}
                    {%- if not loop.last %},{% endif %}
                {%- endfor %}
            )
        {%- endif %}
    from {{ relation }}
{% endmacro %}

{#- Salted SHA-256, hex. NULL stays NULL so "unknown" is not turned into a fake id. -#}
{% macro pii_hash(column) %}
    {{ return(adapter.dispatch('pii_hash')(column)) }}
{% endmacro %}

{% macro default__pii_hash(column) -%}
    {%- set salt = "'" ~ (pii_salt() | replace("'", "''")) ~ "'" -%}
    case
        when {{ column }} is not null then sha256({{ salt }} || cast({{ column }} as varchar))
    end
{%- endmacro %}

{% macro pii_truncate(column, length) %}
    {{ return(adapter.dispatch('pii_truncate')(column, length)) }}
{% endmacro %}

{% macro default__pii_truncate(column, length) -%}
    left(cast({{ column }} as varchar), {{ length }})
{%- endmacro %}

{% macro pii_round(column, digits) %}
    {{ return(adapter.dispatch('pii_round')(column, digits)) }}
{% endmacro %}

{% macro default__pii_round(column, digits) -%}
    round({{ column }}, {{ digits }})
{%- endmacro %}

{#- on-run-start hook: stop before building anything when real data has no salt, instead of
    failing only at the marts and leaving the previous marts in place. -#}
{% macro pii_salt_check() %}
    {%- do pii_salt() -%}
    select 1
{% endmacro %}
