-- Relation N-N campagne <-> composant (racine et chemin complet).

select distinct
    campaign_id,
    component_root,
    component_path
from {{ ref('stg_nhtsa__recalls') }}
where component_root is not null
