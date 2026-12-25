-- Test singulier : toute campagne du fait doit avoir au moins un véhicule lié.
-- Reprend le contrôle de l'ancienne chaîne SQL (tests/test_marts.py), que les tests
-- relationships ne couvrent que dans le sens bridge -> fait.

select f.campaign_id
from {{ ref('fct_campaign') }} as f
left join {{ ref('bridge_campaign_vehicle') }} as v
    on f.campaign_id = v.campaign_id
where v.campaign_id is null
