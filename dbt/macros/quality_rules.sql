{#-
    Single catalog of data quality rules (decision 015). Every rule lives here and nowhere else:
    the intermediate models evaluate them, the quarantine models explain them, and the
    `quality_rules` model publishes the catalog for reports and the dashboard.

    severity:
      block -> the row leaves the clean flow and goes to quarantine.<entity> with the rule id;
      warn  -> the row stays, and the rule id is kept in _warn_rules for reporting.

    condition: SQL that is TRUE when the row VIOLATES the rule, written against the columns of
    the model's `enriched` CTE. A NULL result counts as "not violated", so every rule that
    depends on a parsed value has a parse-error rule next to it.

    To reuse in another project: copy this macro and apply_rules.sql, then list your rules.
-#}
{% macro quality_rules() %}
{{ return({
    'ORD_KEY_DUPLICATE': {'entity': 'orders', 'severity': 'block',
        'description': 'order_id already received in an earlier row',
        'condition': '_dup_rank > 1'},
    'ORD_PARSE_ERROR': {'entity': 'orders', 'severity': 'block',
        'description': 'a date present in the file could not be read',
        'condition': 'len(_parse_errors) > 0'},
    'ORD_PURCHASE_MISSING': {'entity': 'orders', 'severity': 'block',
        'description': 'purchase timestamp is empty',
        'condition': 'purchased_at is null and not list_contains(_parse_errors, \'order_purchase_timestamp\')'},
    'ORD_STATUS_INVALID': {'entity': 'orders', 'severity': 'block',
        'description': 'order_status is not a known Olist status',
        'condition': "coalesce(order_status, '') not in ('delivered', 'shipped', 'canceled', 'unavailable', 'invoiced', 'processing', 'created', 'approved')"},
    'ORD_CUSTOMER_ORPHAN': {'entity': 'orders', 'severity': 'block',
        'description': 'customer_id not found in customers',
        'condition': 'not _customer_exists'},
    'ORD_DELIVERED_BEFORE_PURCHASE': {'entity': 'orders', 'severity': 'block',
        'description': 'delivered to the customer before it was purchased',
        'condition': 'delivered_to_customer_at < purchased_at'},
    'ORD_ITEM_QUARANTINED': {'entity': 'orders', 'severity': 'block',
        'description': 'at least one item of the order is in quarantine (a partial order would misstate revenue)',
        'condition': '_items_blocked > 0'},
    'ORD_DELIVERED_WITHOUT_DATE': {'entity': 'orders', 'severity': 'warn',
        'description': "status 'delivered' but no customer delivery date (excluded from delivery-time metrics)",
        'condition': "order_status = 'delivered' and delivered_to_customer_at is null"},
    'ORD_WITHOUT_ITEMS': {'entity': 'orders', 'severity': 'warn',
        'description': 'order has no items (usually canceled or unavailable)',
        'condition': '_item_rows = 0'},
    'ORD_WITHOUT_PAYMENT': {'entity': 'orders', 'severity': 'warn',
        'description': 'order has no payment',
        'condition': '_payment_rows = 0'},
    'ORD_PAYMENT_MISMATCH': {'entity': 'orders', 'severity': 'warn',
        'description': 'payments differ from items + freight by more than 0.01',
        'condition': 'abs(_payment_total - _item_total) > 0.01'},

    'ITEM_KEY_DUPLICATE': {'entity': 'order_items', 'severity': 'block',
        'description': '(order_id, order_item_id) already received in an earlier row',
        'condition': '_dup_rank > 1'},
    'ITEM_PARSE_ERROR': {'entity': 'order_items', 'severity': 'block',
        'description': 'a number or date present in the file could not be read',
        'condition': 'len(_parse_errors) > 0'},
    'ITEM_ORDER_ORPHAN': {'entity': 'order_items', 'severity': 'block',
        'description': 'order_id not found in orders',
        'condition': 'not _order_exists'},
    'ITEM_PRODUCT_ORPHAN': {'entity': 'order_items', 'severity': 'block',
        'description': 'product_id not found in products',
        'condition': 'not _product_exists'},
    'ITEM_SELLER_ORPHAN': {'entity': 'order_items', 'severity': 'block',
        'description': 'seller_id not found in sellers',
        'condition': 'not _seller_exists'},
    'ITEM_PRICE_NEGATIVE': {'entity': 'order_items', 'severity': 'block',
        'description': 'price below zero',
        'condition': 'price < 0'},
    'ITEM_FREIGHT_NEGATIVE': {'entity': 'order_items', 'severity': 'block',
        'description': 'freight below zero',
        'condition': 'freight_value < 0'},
    'ITEM_PRICE_ZERO': {'entity': 'order_items', 'severity': 'warn',
        'description': 'price is zero',
        'condition': 'price = 0'},
    'ITEM_ORDER_QUARANTINED': {'entity': 'order_items', 'severity': 'block',
        'description': 'the order of this item is in quarantine',
        'condition': '_order_blocked'},

    'PAY_KEY_DUPLICATE': {'entity': 'order_payments', 'severity': 'block',
        'description': '(order_id, payment_sequential) already received in an earlier row',
        'condition': '_dup_rank > 1'},
    'PAY_PARSE_ERROR': {'entity': 'order_payments', 'severity': 'block',
        'description': 'a number present in the file could not be read',
        'condition': 'len(_parse_errors) > 0'},
    'PAY_ORDER_ORPHAN': {'entity': 'order_payments', 'severity': 'block',
        'description': 'order_id not found in orders',
        'condition': 'not _order_exists'},
    'PAY_TYPE_INVALID': {'entity': 'order_payments', 'severity': 'block',
        'description': 'payment_type is not a known Olist type',
        'condition': "coalesce(payment_type, '') not in ('credit_card', 'boleto', 'voucher', 'debit_card', 'not_defined')"},
    'PAY_VALUE_NEGATIVE': {'entity': 'order_payments', 'severity': 'block',
        'description': 'payment value below zero',
        'condition': 'payment_value < 0'},
    'PAY_ORDER_QUARANTINED': {'entity': 'order_payments', 'severity': 'block',
        'description': 'the order of this payment is in quarantine',
        'condition': '_order_blocked'},

    'REV_KEY_DUPLICATE': {'entity': 'order_reviews', 'severity': 'block',
        'description': '(review_id, order_id) already received in an earlier row',
        'condition': '_dup_rank > 1'},
    'REV_PARSE_ERROR': {'entity': 'order_reviews', 'severity': 'block',
        'description': 'a score or date present in the file could not be read',
        'condition': 'len(_parse_errors) > 0'},
    'REV_SCORE_OUT_OF_RANGE': {'entity': 'order_reviews', 'severity': 'block',
        'description': 'review_score is not between 1 and 5',
        'condition': 'review_score not between 1 and 5'},
    'REV_ORDER_ORPHAN': {'entity': 'order_reviews', 'severity': 'block',
        'description': 'order_id not found in orders',
        'condition': 'not _order_exists'},
    'REV_ORDER_QUARANTINED': {'entity': 'order_reviews', 'severity': 'block',
        'description': 'the order of this review is in quarantine',
        'condition': '_order_blocked'},
    'REV_ID_SHARED': {'entity': 'order_reviews', 'severity': 'warn',
        'description': 'the same review_id is attached to more than one order',
        'condition': '_orders_per_review > 1'},

    'CUS_KEY_DUPLICATE': {'entity': 'customers', 'severity': 'block',
        'description': 'customer_id already received in an earlier row',
        'condition': '_dup_rank > 1'},
    'CUS_STATE_INVALID': {'entity': 'customers', 'severity': 'warn',
        'description': 'customer_state is not a Brazilian state code',
        'condition': 'not _state_valid'},
    'CUS_ZIP_INVALID': {'entity': 'customers', 'severity': 'warn',
        'description': 'zip prefix present but not 1 to 5 digits',
        'condition': 'len(_parse_errors) > 0'},

    'SEL_KEY_DUPLICATE': {'entity': 'sellers', 'severity': 'block',
        'description': 'seller_id already received in an earlier row',
        'condition': '_dup_rank > 1'},
    'SEL_STATE_INVALID': {'entity': 'sellers', 'severity': 'warn',
        'description': 'seller_state is not a Brazilian state code',
        'condition': 'not _state_valid'},
    'SEL_ZIP_INVALID': {'entity': 'sellers', 'severity': 'warn',
        'description': 'zip prefix present but not 1 to 5 digits',
        'condition': 'len(_parse_errors) > 0'},

    'PRD_KEY_DUPLICATE': {'entity': 'products', 'severity': 'block',
        'description': 'product_id already received in an earlier row',
        'condition': '_dup_rank > 1'},
    'PRD_NO_CATEGORY': {'entity': 'products', 'severity': 'warn',
        'description': 'product has no category',
        'condition': 'product_category_name is null'},
    'PRD_CATEGORY_UNTRANSLATED': {'entity': 'products', 'severity': 'warn',
        'description': 'category has no English translation',
        'condition': 'product_category_name is not null and not _category_translated'},
    'PRD_PARSE_ERROR': {'entity': 'products', 'severity': 'warn',
        'description': 'a size or weight present in the file could not be read',
        'condition': 'len(_parse_errors) > 0'},
}) }}
{% endmacro %}


{% macro states_list() -%}
    ['AC', 'AL', 'AM', 'AP', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MG', 'MS', 'MT', 'PA', 'PB',
     'PE', 'PI', 'PR', 'RJ', 'RN', 'RO', 'RR', 'RS', 'SC', 'SE', 'SP', 'TO']
{%- endmacro %}


{% macro rule_list(entity, severity, only=none) -%}
    {#- SQL list of the ids of the rules of `entity`/`severity` that the row violates.
        `only`: optional list of rule ids to evaluate (used for the own-rules pass). -#}
    {%- set ids = [] -%}
    {%- for id, r in quality_rules().items() -%}
        {%- if r.entity == entity and r.severity == severity and (only is none or id in only) -%}
            {%- do ids.append(id) -%}
        {%- endif -%}
    {%- endfor -%}
    {%- if ids | length == 0 -%}
        cast([] as varchar[])
    {%- else -%}
        list_filter([
            {%- for id in ids %}
            case when ({{ quality_rules()[id].condition }}) then '{{ id }}' end
            {%- if not loop.last %},{% endif %}
            {%- endfor %}
        ], lambda x: x is not null)
    {%- endif -%}
{%- endmacro %}


{% macro rule_reasons(rule_ids_column) -%}
    {#- Human-readable reasons for a list of rule ids, in the same order. -#}
    list_transform({{ rule_ids_column }}, lambda r: case r
        {%- for id, rule in quality_rules().items() %}
        when '{{ id }}' then '{{ id }}: {{ rule.description | replace("'", "''") }}'
        {%- endfor %}
        else r end)
{%- endmacro %}
