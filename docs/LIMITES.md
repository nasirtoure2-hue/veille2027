# Limites techniques, conformité et bonnes pratiques

## Délais de détection : ce qui est garanti et ce qui ne l'est pas

- La plateforme **interroge** les sources ; elle ne reçoit pas de notification instantanée (aucun des éditeurs suivis ne propose de notification « push » publique).
- Délai maximal ≈ **intervalle de la source + délai de mise à jour du flux par l'éditeur** (+ 30 s de file d'analyse IA). Avec 2-5 min pour les sources prioritaires, une publication apparaît en général en quelques minutes ; certains flux ne sont actualisés par leur éditeur que toutes les 10-15 min.
- Les flux RSS ne contiennent souvent que le titre et un court extrait : l'analyse porte sur ce contenu, pas sur l'article complet (paywall, droit d'auteur). Le résumé l'indique.
- Le délai réel moyen publication → collecte est mesuré dans *Journal & supervision*.
- Une interruption de collecte est toujours signalée : alerte après 3 échecs consécutifs d'une source, bandeau si le collecteur s'arrête, `/api/health` en 503.

## Couverture

- Agences AFP, Reuters, AP : pas de flux public gratuit ; accès direct uniquement sous licence. Couverture indirecte via les médias et agrégateurs.
- Réseaux sociaux (X, TikTok, Telegram…) : non collectés directement (API payantes ou restreintes, enjeux juridiques). Les campagnes y sont suivies via les rapports (VIGINUM, EU DisinfoLab, DFRLab…) et la presse. Une extension est possible via les API officielles, sous réserve de leurs conditions.
- Les URL de flux évoluent : la page *Sources* et `check-sources` permettent de les maintenir.

## Fiabilité de l'analyse

- Classification par règles : rapide et transparente, mais peut produire des faux positifs/négatifs ; la taxonomie est ajustable.
- Analyse IA : consigne de ne rien ajouter qui ne figure pas dans la source et de distinguer faits, allégations, hypothèses et interprétations ; elle peut néanmoins se tromper. Chaque analyse indique le modèle, la date et renvoie à la publication d'origine. **Les niveaux de criticité sont des appréciations analytiques, jamais des certitudes.**
- La détection statistique (pics, termes émergents) nécessite quelques jours d'historique avant d'être significative ; la plateforme n'affiche rien plutôt que d'inventer une tendance.
- Aucune publication n'est fabriquée : tout élément du fil provient d'une source identifiée, avec lien d'origine.

## Rétention courte (si VEILLE_RETENTION_DAYS > 0)

Avec une rétention de 2 jours, l'historique détaillé n'est pas conservé : recherche et fil limités à aujourd'hui et hier,
suivi des menaces sur plusieurs semaines réduit aux compteurs quotidiens et aux synthèses, pas d'alerte « sujet émergent »
(comparaison impossible sans historique). Exporter en CSV ce qui doit être gardé.

## Conformité juridique (à valider par votre service juridique)

- **Droit d'auteur** : seuls les métadonnées, titres, liens et extraits diffusés par les éditeurs dans leurs flux sont conservés et affichés (usage interne de veille). Le texte intégral éventuellement lu sur des pages institutionnelles sert uniquement à l'analyse et n'est pas republié. Pas d'archivage de PDF sans autorisation de diffusion (option par source).
- **Conditions d'utilisation** : privilégier flux et API ; pour les pages HTML, respect de `robots.txt`, fréquence modérée, identification par un User-Agent explicite (renseigner un contact dans `VEILLE_USER_AGENT`).
- **RGPD** : les publications mentionnent des personnes (élus, candidats) ; il s'agit de données publiques traitées pour une finalité de veille. Tenir le traitement à votre registre, limiter l'accès (comptes nominatifs), définir une durée de conservation, héberger dans l'UE. Les comptes utilisateurs contiennent identifiant, e-mail et journal d'audit.
- **Données transmises à l'IA** : titre, extrait et URL des publications (données publiques) sont envoyés à l'API d'Anthropic pour analyse. Aucune donnée utilisateur n'est transmise. Désactivable (`VEILLE_AI_ENABLED=0`).
- **Neutralité** : la plateforme suit des risques, pas des opinions politiques ; la taxonomie et les consignes de l'IA sont formulées de façon neutre.
