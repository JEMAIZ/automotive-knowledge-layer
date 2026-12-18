-- Test singulier : pour chaque campagne, potentially_affected du fait doit être égal
-- à la valeur dédoublonnée du staging.
-- Un écart signale soit un double comptage, soit une révision non absorbée
-- par l'incrémental (au-delà de la fenêtre lookback) : il faut alors un --full-refresh.

with expected as (

    select
        campaign_id,
        max(potentially_affected) as potentially_affected
    from {{ ref('stg_nhtsa__recalls') }}
    group by campaign_id

),

actual as (

    select
        campaign_id,
        potentially_affected
    from {{ ref('fct_campaign') }}

)

select
    coalesce(e.campaign_id, a.campaign_id) as campaign_id,
    e.potentially_affected as expected_potaff,
    a.potentially_affected as actual_potaff
from expected as e
full outer join actual as a on e.campaign_id = a.campaign_id
where e.potentially_affected is distinct from a.potentially_affected
