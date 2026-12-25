"""Tirage reproductible de campagnes pour construire les jeux d'évaluation.

Le tirage ne dépend ni du moteur ni de sa version : les campagnes sont ordonnées
par md5(campaign_id || ':' || graine), puis on prend les premières de chaque domaine.
Même base, même graine -> même tirage, sur n'importe quelle machine.

On ne retient que des campagnes rattachées à UN SEUL domaine : la réponse attendue
d'une question est alors sans ambiguïté sur le domaine.
"""
from __future__ import annotations

SAMPLE_SQL = """
with single_domain as (
    select b.campaign_id, any_value(d.domain) as domain
    from marts.bridge_campaign_component as b
    inner join marts.dim_component_domain as d on b.component_root = d.component_root
    where d.inferable
    group by b.campaign_id
    having count(distinct d.domain) = 1
),
ranked as (
    select
        s.domain,
        s.campaign_id,
        row_number() over (partition by s.domain order by md5(s.campaign_id || ':' || ?)) as rnk
    from single_domain as s
),
vehicles as (
    select
        campaign_id,
        count(*) as vehicle_count,
        string_agg(make || ' ' || coalesce(model_name, '?') || ' ' || coalesce(cast(model_year as varchar), '?'), ' | '
                   order by make, model_name, model_year) as vehicles
    from marts.bridge_campaign_vehicle
    group by campaign_id
)
select
    r.domain,
    r.campaign_id,
    f.manufacturer,
    f.report_received_date,
    v.vehicle_count,
    v.vehicles,
    pd.passage_text as defaut_consequence,
    pr.passage_text as reparation,
    pn.passage_text as notes
from ranked as r
inner join marts.fct_campaign as f on r.campaign_id = f.campaign_id
left join vehicles as v on r.campaign_id = v.campaign_id
left join marts.kb_passages as pd on pd.passage_id = r.campaign_id || ':defaut_consequence'
left join marts.kb_passages as pr on pr.passage_id = r.campaign_id || ':reparation'
left join marts.kb_passages as pn on pn.passage_id = r.campaign_id || ':notes'
where r.rnk <= ?
order by r.domain, r.rnk
"""

COLUMNS = ["domain", "campaign_id", "manufacturer", "report_received_date", "vehicle_count",
           "vehicles", "defaut_consequence", "reparation", "notes"]


def sample(con, per_domain: int = 4, seed: str = "42") -> list[dict]:
    rows = con.execute(SAMPLE_SQL, [seed, per_domain]).fetchall()
    return [dict(zip(COLUMNS, r)) for r in rows]
