-- Passages de la base de connaissances : jusqu'à trois par campagne.
-- Un passage ne mélange jamais deux classifications :
--   defaut_consequence -> public      (défaut et conséquence, gardés ensemble)
--   reparation         -> apres_vente (action corrective)
--   notes              -> interne     (notes)
-- Les classifications sont SIMULÉES : toutes les données NHTSA sont publiques.
-- Un champ vide ou blanc ne produit pas de passage.

with campaigns as (

    select
        campaign_id,
        recall_type,
        report_received_date,
        defect_text,
        consequence_text,
        remedy_text,
        notes_text
    from {{ ref('fct_campaign') }}

),

campaign_domains as (

    select
        b.campaign_id,
        list(distinct d.domain order by d.domain) as domains,
        bool_and(d.excluded_by_default) as excluded_by_default
    from {{ ref('bridge_campaign_component') }} as b
    inner join {{ ref('dim_component_domain') }} as d
        on b.component_root = d.component_root
    group by b.campaign_id

),

candidates as (

    select
        campaign_id,
        'defaut_consequence' as passage_type,
        'public' as classification,
        concat_ws(chr(10), nullif(trim(defect_text), ''), nullif(trim(consequence_text), '')) as passage_text
    from campaigns

    union all

    select
        campaign_id,
        'reparation' as passage_type,
        'apres_vente' as classification,
        nullif(trim(remedy_text), '') as passage_text
    from campaigns

    union all

    select
        campaign_id,
        'notes' as passage_type,
        'interne' as classification,
        nullif(trim(notes_text), '') as passage_text
    from campaigns

)

select
    c.campaign_id || ':' || c.passage_type as passage_id,
    c.campaign_id,
    c.passage_type,
    c.classification,
    c.passage_text,
    coalesce(d.domains, []) as domains,
    coalesce(d.excluded_by_default, false) as excluded_by_default,
    m.recall_type,
    m.report_received_date
from candidates as c
inner join campaigns as m
    on c.campaign_id = m.campaign_id
left join campaign_domains as d
    on c.campaign_id = d.campaign_id
where coalesce(c.passage_text, '') <> ''
