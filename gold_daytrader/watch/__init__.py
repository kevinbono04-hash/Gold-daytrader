"""Worker de surveillance continue (étape C) : suit le dernier plan gelé, enregistre les événements, notifie.

Code pur : aucun agent IA, aucun ordre. Les données Twelve Data du plan gratuit sont QUASI TEMPS RÉEL
(bougies 5m closes, interrogées toutes les `interval` secondes) : jamais présentées comme du temps réel.
"""
