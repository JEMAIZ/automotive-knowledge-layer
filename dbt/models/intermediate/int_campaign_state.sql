-- Passage du grain "ligne source" au grain CAMPAGNE.
-- C'est ici qu'on neutralise le double comptage : potaff est répété
-- sur chaque ligne véhicule/composant, on ne le somme donc jamais, on le dédoublonne.

with recalls as (

    select * from {{ ref('stg_nhtsa__recalls') }}

),

campaign as (

    select
        campaign_id,
        any_value(manufacturer) as manufacturer,
        any_value(recall_type) as recall_type,
        min(report_received_date) as report_received_date,
        max(potentially_affected) as potentially_affected,
        bool_or(do_not_drive) as do_not_drive,
        bool_or(park_outside) as park_outside,
        any_value(defect_text) as defect_text,
        any_value(consequence_text) as consequence_text,
        any_value(remedy_text) as remedy_text,
        any_value(notes_text) as notes_text,
        count(*) as source_line_count
    from recalls
    group by campaign_id

)

select * from campaign
