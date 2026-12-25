-- Staging : typage et nettoyage, sans changer le grain du fichier source
-- (une ligne = une campagne x véhicule x composant).

with source as (

    select * from {{ source('nhtsa', 'recalls') }}

),

renamed as (

    select
        record_id,
        campno as campaign_id,
        upper(trim(maketxt)) as make,
        upper(trim(modeltxt)) as model_name,
        -- RCL.txt : 9999 = année inconnue ou sans objet (pneus, équipements, systèmes de conduite).
        nullif(try_cast(yeartxt as integer), 9999) as model_year,
        upper(trim(compname)) as component_path,
        upper(trim(split_part(compname, ':', 1))) as component_root,
        trim(mfgname) as manufacturer,
        rcltypecd as recall_type,
        try_cast(potaff as bigint) as potentially_affected,
        try_strptime(rcdate, '%Y%m%d')::date as report_received_date,
        desc_defect as defect_text,
        consequence_defect as consequence_text,
        corrective_action as remedy_text,
        notes as notes_text,
        coalesce(upper(trim(do_not_drive)) in ('YES', 'Y'), false) as do_not_drive,
        coalesce(upper(trim(park_outside)) in ('YES', 'Y'), false) as park_outside
    from source
    where campno is not null

)

select * from renamed
