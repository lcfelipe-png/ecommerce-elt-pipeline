select
    {{ clean_zip_prefix('geolocation_zip_code_prefix') }} as zip_code_prefix,
    {{ parse_double('geolocation_lat') }} as latitude,
    {{ parse_double('geolocation_lng') }} as longitude,
    {{ clean_city('geolocation_city') }} as city,
    {{ clean_state('geolocation_state') }} as state,
    {{ parse_errors([
        ['geolocation_zip_code_prefix', clean_zip_prefix('geolocation_zip_code_prefix')],
        ['geolocation_lat', parse_double('geolocation_lat')],
        ['geolocation_lng', parse_double('geolocation_lng')],
    ]) }} as _parse_errors,
    {{ lineage_columns() }}
from {{ source('raw', 'geolocation') }}
