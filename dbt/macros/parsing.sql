{#- Parsing and standardization helpers used by the staging models.
    Each parse_* macro returns NULL when the text cannot be read; the staging model then
    lists that column in _parse_errors, so nothing fails silently. -#}

{% macro parse_decimal(column) -%}
    -- accepts 12.50, 12,50 and 1.234,56 (Brazilian thousands); anything else -> null,
    -- including US thousands 1,234.56, which would be ambiguous with 1,234 (= 1.234)
    case
        when regexp_matches(trim({{ column }}), '^-?\d{1,3}(\.\d{3})+,\d+$')
            then try_cast(replace(replace(trim({{ column }}), '.', ''), ',', '.') as decimal(14, 2))
        when regexp_matches(trim({{ column }}), '^-?\d+([.,]\d+)?$')
            then try_cast(replace(trim({{ column }}), ',', '.') as decimal(14, 2))
    end
{%- endmacro %}

{% macro parse_double(column) -%}
    case
        when regexp_matches(trim({{ column }}), '^-?\d+([.,]\d+)?$')
            then try_cast(replace(trim({{ column }}), ',', '.') as double)
    end
{%- endmacro %}

{% macro parse_integer(column) -%}
    case
        when regexp_matches(trim({{ column }}), '^-?\d+$')
            then try_cast(trim({{ column }}) as integer)
    end
{%- endmacro %}

{% macro parse_timestamp(column) -%}
    -- ISO first, then Brazilian dd/mm/yyyy, with or without time
    coalesce(
        try_strptime(trim({{ column }}), '%Y-%m-%d %H:%M:%S'),
        try_strptime(trim({{ column }}), '%d/%m/%Y %H:%M:%S'),
        try_strptime(trim({{ column }}), '%Y-%m-%d'),
        try_strptime(trim({{ column }}), '%d/%m/%Y')
    )
{%- endmacro %}

{% macro clean_text(column) -%}
    nullif(trim({{ column }}), '')
{%- endmacro %}

{% macro clean_city(column) -%}
    -- "São Paulo ", "sao paulo" -> "sao paulo"
    nullif(lower(strip_accents(trim({{ column }}))), '')
{%- endmacro %}

{% macro clean_state(column) -%}
    nullif(upper(trim({{ column }})), '')
{%- endmacro %}

{% macro clean_zip_prefix(column) -%}
    -- 5-digit prefix, left-padded (a CSV opened in Excel loses the leading zero)
    case when regexp_matches(trim({{ column }}), '^\d{1,5}$') then lpad(trim({{ column }}), 5, '0') end
{%- endmacro %}

{% macro parse_errors(pairs) -%}
    {#- pairs: list of [raw_column, parsed_expression]. Returns the list of raw columns that
        had a value but could not be parsed (empty list when everything parsed). -#}
    list_filter([
        {%- for raw, parsed in pairs %}
        case when {{ clean_text(raw) }} is not null and ({{ parsed }}) is null then '{{ raw }}' end
        {%- if not loop.last %},{% endif %}
        {%- endfor %}
    ], lambda x: x is not null)
{%- endmacro %}

{% macro lineage_columns() -%}
    _batch_id,
    _load_id,
    _source_file,
    _row_number
{%- endmacro %}
