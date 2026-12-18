-- Relation N-N campagne <-> véhicule (marque, modèle, année).

select distinct
    campaign_id,
    make,
    model_name,
    model_year
from {{ ref('stg_nhtsa__recalls') }}
