-- Test singulier (avertissement) : aucune note ne doit contenir la phrase standard NHTSA.
-- Un résultat signale une variante que l'expression régulière de kb_passages ne couvre pas.
-- Diagnostic : python scripts/data_quality_report.py --show-residual-notes 15

{{ config(severity='warn') }}

select
    passage_id,
    passage_text
from {{ ref('kb_passages') }}
where
    passage_type = 'notes'
    and strpos(upper(passage_text), 'VEHICLE SAFETY HOTLINE') > 0
