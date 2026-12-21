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

Combinaison de la présence de termes de risque (thèmes A-F, pondérés, titre compté double), du rattachement à l'échéance électorale (présidentielle, scrutin, candidats…) et du contexte français. Les publications sous le seuil `VEILLE_MIN_RELEVANCE` (20 par défaut) sont écartées comme hors sujet, sauf pour les sources marquées « tout conserver ». L'analyse IA est réservée aux publications de pertinence ≥ `VEILLE_AI_MIN_RELEVANCE` (35).

## A. Sécurité et ordre public

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| A1 | Terrorisme et extrémisme violent | terroris, attentat, djihad, jihad, dgsi, pnat, extrémis, ultradroite |
| A2 | Violences politiques | violence politique, violences politiques, political violence, agression d'un élu, agressions d'élus, agressé, permanence vandalisée, permanence saccagée |
| A3 | Radicalisation | radicalis, groupuscule, dissolution, mouvance, milice |
| A4 | Menaces contre candidats, élus, institutions | menace de mort, menaces de mort, death threat, menacé, protection rapprochée, tentative d'assassinat, assassinat, harcèlement des élus |
| A5 | Troubles à l'ordre public | émeute, riot, affrontements, maintien de l'ordre, black bloc, manifestation violente, dégradations, couvre-feu |
| A6 | Menaces sur les opérations électorales | bureau de vote, bureaux de vote, urnes, fraude électorale, electoral fraud, dépouillement, procurations, listes électorales |

## B. Désinformation et manipulation de l'information

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| B1 | Campagnes de désinformation | désinformation, disinformation, misinformation, infox, fake news, fausses informations, fausse information, manipulation de l'information |
| B2 | Ingérences étrangères (informationnelles) | ingérence, interference, foreign influence, influence étrangère, viginum, doppelgänger, doppelganger, storm-1516 |
| B3 | Fausses informations sur candidats et institutions | rumeur, fausse rumeur, diffamation, faux site, usurpation, typosquatting, site clone, faux articles |
| B4 | Manipulation des réseaux sociaux | bots, bot network, faux comptes, fake accounts, inauthentic, comportement inauthentique, astroturf, trolls |
| B5 | Deepfakes et contenus générés par IA | deepfake, hypertrucage, trucage, contenu généré par ia, ia générative, generative ai, voice cloning, clonage de voix |
| B6 | Opérations informationnelles coordonnées / cyberactivisme | opération d'influence, influence operation, coordinated, coordonnée, campagne coordonnée, hacktivis, cyberactivis, lutte informationnelle |

## C. Cyber et numérique

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| C1 | Cyberattaques contre les institutions | cyberattaqu, cyber-attaqu, cyberattack, cyber attack, cybersécurité, cybersecurity, piratage, piraté |
| C2 | Attaques contre les systèmes électoraux | vote électronique, e-voting, système électoral, election infrastructure, procuration en ligne, maprocuration, plateforme électorale |
| C3 | Rançongiciels et attaques informatiques | rançongiciel, ransomware, lockbit, extorsion, ddos, déni de service, noname057, malware |
| C4 | Compromission de données sensibles | fuite de données, data breach, data leak, fuite, leak, exfiltration, hack and leak, macronleaks |
| C5 | Attaques contre les infrastructures numériques | infrastructure critique, infrastructures critiques, critical infrastructure, sabotage, câble sous-marin, panne massive, réseau électrique |
| C6 | Menaces contre médias et organisations politiques | site du parti, partis politiques, équipe de campagne, campaign staff, média piraté, journalistes visés, espionnage, espionage |

## D. Politique et institutionnel

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| D1 | Instabilité politique et institutionnelle | motion de censure, censure du gouvernement, dissolution, démission du gouvernement, instabilité, crise politique, crise institutionnelle, remaniement |
| D2 | Crise de confiance envers les institutions | défiance, crise de confiance, confiance dans les institutions, abstention, baromètre de la confiance, cevipof, antiparlementaris |
| D3 | Contestation des résultats et de la légitimité | contestation des résultats, contester les résultats, élection volée, stolen election, fraude massive, légitimité du scrutin, recours, annulation de l'élection |
| D4 | Blocage institutionnel | blocage institutionnel, paralysie, article 16, vacance du pouvoir, budget rejeté, shutdown, loi spéciale |
| D5 | Tensions politiques à risque | polarisation politique, tensions politiques, inéligibilité, ineligibility, exécution provisoire, procès, condamnation, affaire judiciaire |

## E. Géopolitique et ingérences étrangères

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| E1 | Influence d'États étrangers | russie, russia, kremlin, chine, china, iran, azerbaïdjan, azerbaijan |
| E2 | Opérations de déstabilisation | déstabilisation, destabiliz, destabilis, guerre hybride, hybrid warfare, hybrid threat, menace hybride, menaces hybrides |
| E3 | Interférences dans le débat public | ingérence dans les élections, election interference, election meddling, interférence, ingérence étrangère, foreign interference |
| E4 | Instrumentalisation des tensions internationales | ukraine, gaza, israël, nouvelle-calédonie, outre-mer, afrique, sahel, instrumentalis |
| E5 | Financement étranger illicite | financement étranger, foreign funding, prêt russe, financement illégal, financement illicite, dark money, corruption, blanchiment |
| E6 | Réseaux d'influence étrangers | agent d'influence, agents d'influence, réseau d'influence, influence network, lobbying, proxy, relais d'influence, espion |

## F. Sociétal et économique

| Code | Risque | Exemples de mots-clés |
|---|---|---|
| F1 | Tensions sociales | tensions sociales, colère sociale, malaise social, fracture sociale, mécontentement |
| F2 | Mobilisations et mouvements contestataires | grève, strike, mobilisation, manifestation, gilets jaunes, bloquons tout, intersyndicale, blocage |
| F3 | Polarisation de la société | polarisation, polarization, fracturation, archipellisation, clivage, radicalité |
| F4 | Violences et tensions communautaires | communautaris, antisémit, antisemit, islamophob, racis, haine, hate crime, violences urbaines |
| F5 | Crises économiques | dette publique, déficit, agences de notation, dégradation de la note, récession, inflation, pouvoir d'achat, chômage |
| F6 | Perturbation des transports et services essentiels | pénurie, panne, transports perturbés, grève sncf, grève ratp, blackout, coupure d'électricité, services essentiels |

## Acteurs suivis (dictionnaire)

- **institution** : VIGINUM, ANSSI, SGDSN, CERT-FR, DGSI, DGSE, ARCOM, CNCCFP, CNIL, HATVP, Conseil constitutionnel, Conseil d'État, Assemblée nationale, Sénat, Élysée, Matignon, Ministère de l'Intérieur, Commission européenne, Parlement européen, OTAN, NATO, ENISA, EEAS, SEAE, Europol, Cour des comptes, PNAT, Parquet national financier
- **parti** : Rassemblement national, La France insoumise, Renaissance, Les Républicains, Parti socialiste, Les Écologistes, Reconquête, Horizons, MoDem, Parti communiste, Place publique, UDR, Debout la France, Lutte ouvrière, NPA
- **etat** : Russie, Chine, Iran, Azerbaïdjan, Turquie, Algérie, Biélorussie, Corée du Nord, États-Unis, Ukraine, Israël, Qatar
- **operation** : Doppelgänger, Storm-1516, Storm-1679, Matriochka, Portal Kombat, Pravda, Spamouflage, NoName057(16), APT28, APT29, Sandworm, LockBit, Ghostwriter, CopyCop
- **plateforme** : Twitter, TikTok, Telegram, Meta, Facebook, Instagram, YouTube, Google, Microsoft, OpenAI, Bluesky, VKontakte, Rumble

Les autres acteurs sont extraits automatiquement (heuristique sur les noms propres, ou analyse IA avec rôle de l'acteur).
