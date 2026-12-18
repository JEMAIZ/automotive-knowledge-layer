{# Test de volume : échoue si le modèle a moins de min_rows lignes.
   Une source vide fait passer tous les autres tests :
   seul un contrôle de volume la détecte. #}
{% test row_count_at_least(model, min_rows) %}

select count(*) as row_count
from {{ model }}
having count(*) < {{ min_rows }}

{% endtest %}