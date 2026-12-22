# Classification des risques et des thématiques

_Document généré depuis `config/taxonomy.yaml` (`python tools_gen_docs.py`)._

La classification combine (1) des **règles par mots-clés** toujours actives et (2) une **analyse IA** facultative qui affine thèmes, risques, criticité et signaux faibles. Les mots-clés sont modifiables dans `config/taxonomy.yaml` (redémarrer web et collecteur ensuite).

## Niveaux de criticité (appréciation analytique, non une certitude)

| Niveau | Signification |
|---|---|
| Faible | Information de contexte, sans risque identifié pour le scrutin |
| Modéré | Risque à suivre ; élément potentiellement préoccupant |
| Élevé | Menace sérieuse ou incident avéré significatif |
| Critique | Menace grave ou imminente, incident majeur |

## Score de pertinence (0-100)

Combinaison de la présence de termes de risque (thèmes A-J, pondérés, titre compté double), du rattachement à l'échéance électorale (présidentielle, scrutin, candidats…) et du contexte français. Les publications sous le seuil `VEILLE_MIN_RELEVANCE` (20 par défaut) sont écartées comme hors sujet, sauf pour les sources marquées « tout conserver ». L'analyse IA est réservée aux publications de pertinence ≥ `VEILLE_AI_MIN_RELEVANCE` (35).

## A. Ingérences étrangères — niveau estimé : critique

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| A1 | Russie et opérations nommées (Matriochka, Storm-1516, CopyCop) | russie, russia, russe, kremlin, poutine, putin, matriochka, matryoshka |
| A2 | Faux médias, usurpation de logos, faux comptes | faux médias, faux média, faux site, site* miroir, sites clones, usurpation, logo usurpé, logos usurpés |
| A3 | Mercenaires de l'influence et diaspora | mercenaires de l'influence, mercenaire, officine, société* d'influence, diaspora, agent* d'influence |
| A4 | Espionnage et agents de proximité | espionnage, espion, espionage, agent* de proximité, agent* étranger, recrutement* par un service, dgsi |

## B. Terrorisme et violences politiques — niveau estimé : critique

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| B1 | Projet d'attentat et jihadisme | projet d'attentat, attentat, terroris, jihadis, djihadis, jihad, djihad, pnat |
| B2 | Ultradroite et ultragauche | ultradroite, ultra-droite, ultragauche, ultra-gauche, extrême droite radicale, groupuscule, milice, radicalis |
| B3 | Menaces de mort et violences contre partis et candidats | menace* de mort, death threat, siège d* parti, siège du rn, siège de lfi, siège de la france insoumise, siège du rassemblement national, siège de renaissance |
| B4 | Sécurité des meetings et protection des candidats | protection des candidats, protection rapprochée, sécurité des candidats, sécurité des meetings, sécurité du meeting, meeting perturbé, meeting interrompu, meeting sous haute sécurité |

## C. Cyberattaques — niveau estimé : critique

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| C1 | Piratage de partis et fuites de données de militants | piratage, piraté, hack, cyberattaqu, cyber-attaqu, cyberattack, fuite de données, fuite* de données |
| C2 | Hack and leak | hack and leak, hack-and-leak, macronleaks, macron leaks, documents piratés, e-mails piratés, mails piratés |
| C3 | Hameçonnage, DDoS et rançongiciels | hameçonnage, phishing, ddos, déni de service, noname057, rançongiciel, ransomware, logiciel malveillant |
| C4 | Prestataires, messageries et parrainages électroniques | prestataire* informatique, prestataire* de campagne, chaîne d'approvisionnement, supply chain, messagerie* piratée, messageries chiffrées, messageries cryptées, boucle* signal |

## D. Désinformation et IA — niveau estimé : élevé

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| D1 | Deepfakes et clonage de voix | deepfake, deep fake, hypertrucage, vidéo truquée, vidéos truquées, clonage de voix, voix clonée, voice cloning |
| D2 | Rumeurs sur la santé et faux sondages | rumeur, état de santé, santé du candidat, santé de la candidate, faux sondage, sondage* bidon, sondage* truqué, commission des sondages |
| D3 | Bots, algorithmes et microciblage | bots, bot, réseau* de bots, algorithme, algorithm, microciblage, micro-ciblage, ciblage politique |
| D4 | Influenceurs et silence électoral | influenceu, silence électoral, période de réserve, réserve électorale |
| D5 | Désinformation (général) | désinformation, disinformation, infox, fake news, fausse* information, manipulation de l'information, propagande |

## E. Contestation du résultat — niveau estimé : élevé

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| E1 | Accusations de fraude et sincérité du scrutin | fraude, frauduleu, truqué, élection volée, stolen election, sincérité du scrutin, sincérité de l'élection, intégrité du scrutin |
| E2 | Recours et annulation | recours électoral, recours devant le conseil constitutionnel, recours contre l'élection, contentieux électoral, annulation de l'élection, annuler l'élection, annulation du scrutin, contestation des résultats |
| E3 | Complotisme, scénario roumain et défiance | complotis, conspiration, scénario roumain, scenario roumain, roumanie, romania, défiance, crise de confiance |
| E4 | Dates du scrutin | dates du scrutin, date du scrutin, dates de l'élection, date de l'élection, élection* avancée, scrutin avancé, date de la présidentielle, présidentielle anticipée |

## F. Troubles à l'ordre public — niveau estimé : élevé

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| F1 | Émeutes et affrontements | émeute, riot, affrontement* entre militants, affrontement* violent, heurts, violences urbaines, black bloc, maintien de l'ordre |
| F2 | Manifestations, 1er-Mai et blocages | manifestation, manifestant, 1er-mai, 1er mai, premier mai, blocage, bloquons tout, grève |
| F3 | Soirée électorale | soirée électorale, soir du second tour, soir du premier tour, soir de l'élection |

## G. Menaces hybrides — niveau estimé : élevé

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| G1 | Sabotage et drones | sabotage, saboté, drone, menace* hybride, guerre hybride, hybrid threat, hybrid warfare, déstabilisation |
| G2 | Réseau électrique, télécoms et transports | réseau électrique, coupure* d'électricité, blackout, panne géante, télécom, telecom, réseau ferroviaire, infrastructure* de transport |
| G3 | Câbles sous-marins | câble* sous-marin, cable* sous-marin, undersea cable, submarine cable |

## H. Financement — niveau estimé : modéré

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| H1 | Prêts étrangers et refus des banques | prêt* étranger, prêt russe, prêt hongrois, banque* étrangère, refus des banques, banques refusent, refusent de prêter, banque de la démocratie |
| H2 | Dons dissimulés, prête-noms et cryptoactifs | dons dissimulés, don* illégal, dons illicites, prête-nom, cryptoactif, crypto-actif, cryptomonnaie, bitcoin |
| H3 | Comptes de campagne et dépenses non déclarées | comptes de campagne, compte de campagne, dépenses non déclarées, dépense* de campagne, financement de la campagne, financement de campagne, cnccfp, plafond des dépenses |

## I. Organisation du vote — niveau estimé : modéré

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| I1 | Listes électorales et procurations | listes électorales, liste électorale, inscription* sur les listes, procuration, maprocuration, radiation* des listes, mal inscrit |
| I2 | Assesseurs et bureaux de vote | assesseur, bureau* de vote, dépouillement, machines à voter |
| I3 | Outre-mer et vote à l'étranger | outre-mer, ultramarin, vote à l'étranger, français de l'étranger, français établis hors de france, vote par internet, vote électronique, consulat |
| I4 | Remontée des résultats | remontée des résultats, transmission des résultats, proclamation des résultats, résultats officiels |

## J. Juridique et institutionnel — niveau estimé : modéré

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| J1 | Inéligibilité | inéligibilit, inéligible, ineligib, exécution provisoire, procès en appel, cour d'appel |
| J2 | Parrainages | parrainage, 500 signatures, signatures d'élus |
| J3 | Décès ou empêchement d'un candidat | décès d'un candidat, décès du candidat, empêchement, candidat empêché, retrait de candidature |
| J4 | Temps de parole | temps de parole, équité du temps de parole, pluralisme, arcom |
| J5 | Loi anti-ingérences | loi anti-ingérence, loi contre les ingérences, loi sur les ingérences, proposition de loi* ingérence, loi ingérence, loi* visant à prévenir les ingérences |

## Acteurs suivis (dictionnaire)

- **institution** : VIGINUM, ANSSI, SGDSN, CERT-FR, DGSI, DGSE, ARCOM, CNCCFP, CNIL, HATVP, Conseil constitutionnel, Conseil d'État, Assemblée nationale, Sénat, Élysée, Matignon, Ministère de l'Intérieur, Commission européenne, Parlement européen, OTAN, NATO, ENISA, EEAS, SEAE, Europol, Cour des comptes, PNAT, Parquet national financier
- **parti** : Rassemblement national, La France insoumise, Renaissance, Les Républicains, Parti socialiste, Les Écologistes, Reconquête, Horizons, MoDem, Parti communiste, Place publique, UDR, Debout la France, Lutte ouvrière, NPA
- **etat** : Russie, Chine, Iran, Azerbaïdjan, Turquie, Algérie, Biélorussie, Corée du Nord, États-Unis, Ukraine, Israël, Qatar
- **operation** : Doppelgänger, Storm-1516, Storm-1679, Matriochka, Portal Kombat, Pravda, Spamouflage, NoName057(16), APT28, APT29, Sandworm, LockBit, Ghostwriter, CopyCop
- **plateforme** : Twitter, TikTok, Telegram, Meta, Facebook, Instagram, YouTube, Google, Microsoft, OpenAI, Bluesky, VKontakte, Rumble

Les autres acteurs sont extraits automatiquement (heuristique sur les noms propres, ou analyse IA avec rôle de l'acteur).
