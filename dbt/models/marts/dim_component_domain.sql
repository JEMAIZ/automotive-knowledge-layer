-- Dimension du référentiel métier : racine de composant NHTSA -> domaine.
-- La source est semantic/glossary.yml, exportée dans le seed component_domain.

select
    component_root,
    domain,
    domain_label,
    excluded_by_default,
    inferable
from {{ ref('component_domain') }}
