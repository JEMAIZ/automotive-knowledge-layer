-- Test singulier : toute racine de composant présente dans les données doit être
-- rattachée à un domaine du référentiel. Une nouvelle catégorie NHTSA arrête le
-- build au lieu de laisser des campagnes hors référentiel.
-- Correction : ajouter la racine dans semantic/glossary.yml, puis
-- python scripts/export_glossary_seed.py.

select distinct b.component_root
from {{ ref('bridge_campaign_component') }} as b
left join {{ ref('dim_component_domain') }} as d
    on b.component_root = d.component_root
where d.component_root is null
