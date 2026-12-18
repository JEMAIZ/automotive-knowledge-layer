-- Dimension constructeur : une ligne par constructeur.
-- Clé de substitution par hachage : stable d'un run à l'autre, sans séquence à gérer.

select distinct
    md5(manufacturer) as manufacturer_key,
    manufacturer as manufacturer_name
from {{ ref('int_campaign_state') }}
where manufacturer is not null
