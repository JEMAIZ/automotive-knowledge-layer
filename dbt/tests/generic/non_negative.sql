{# Test générique maison : échoue sur toute valeur strictement négative (NULL accepté).
   select * plutôt que la seule colonne : on garde la ligne entière pour diagnostiquer. #}
{% test non_negative(model, column_name) %}

select *
from {{ model }}
where {{ column_name }} < 0

{% endtest %}