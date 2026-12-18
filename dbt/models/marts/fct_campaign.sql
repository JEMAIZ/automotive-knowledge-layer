{{
    config(
        materialized='incremental',
        incremental_strategy='delete+insert',
        unique_key='campaign_id',
        on_schema_change='fail'
    )
}}

-- Fait au grain CAMPAGNE, chargé en incrémental.
-- À chaque run, on ne recalcule que les campagnes reçues dans la fenêtre
-- [max(date déjà chargée) - lookback_days ; +inf[. delete+insert remplace
-- les campagnes déjà présentes (unique_key) : une révision récente de potaff
-- est donc absorbée. Une révision plus ancienne que la fenêtre ne l'est PAS :
-- elle est tracée par snap_campaign et corrigée par un --full-refresh périodique.

with campaign as (

    select * from {{ ref('int_campaign_state') }}

    {% if is_incremental() %}
        where report_received_date >= (
            select max(already_loaded.report_received_date) - to_days({{ var('lookback_days') }})
            from {{ this }} as already_loaded
        )
    {% endif %}

)

select
    campaign_id,
    md5(manufacturer) as manufacturer_key,
    manufacturer,
    recall_type,
    report_received_date,
    potentially_affected,
    do_not_drive,
    park_outside,
    defect_text,
    consequence_text,
    remedy_text,
    notes_text,
    current_timestamp::timestamp as loaded_at
from campaign
