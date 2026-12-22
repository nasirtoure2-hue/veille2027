# Héberger gratuitement sur Google Cloud (machine e2-micro « Always Free »)

Google Cloud offre en permanence une petite machine virtuelle gratuite (e2-micro : 2 processeurs partagés,
1 Go de RAM, 30 Go de disque standard) dans trois régions des États-Unis. La plateforme y tourne 24 h/24,
ordinateur personnel éteint. Conditions à vérifier sur https://cloud.google.com/free/docs/free-cloud-features
avant de commencer : elles peuvent changer.

> Les intitulés des menus ci-dessous viennent de la console Google Cloud telle que je la connais ; ils
> peuvent différer légèrement.

## Ce qui reste gratuit, et ce qui ne l'est pas

- Gratuit : **une** e2-micro dans **us-west1 (Oregon), us-central1 (Iowa) ou us-east1 (Caroline du Sud)**,
  avec un disque **standard** (pas « équilibré » ni « SSD ») de 30 Go maximum.
- Une carte bancaire est demandée à l'inscription (vérification). L'essai de 300 $ ne vous engage pas.
- Le trafic sortant gratuit est limité (1 Go/mois depuis l'Amérique du Nord). Consulter le site depuis la
  France en consomme peu ; la collecte (trafic entrant) n'est pas comptée.
- **Créez une alerte budgétaire à 1 €** (Facturation → Budgets et alertes) pour être prévenu de tout coût.

## Étapes

1. **Compte** : https://console.cloud.google.com → créez un projet (ex. `veille2027`) et activez la facturation.
2. **Machine** : Compute Engine → Instances de VM → Créer une instance.
   - Nom : `veille2027` ; Région : `us-central1` (ou us-west1 / us-east1) ; Type : **e2-micro**.
   - Disque de démarrage : **Ubuntu 24.04 LTS**, type **Disque persistant standard**, **30 Go**.
   - Pare-feu : cochez **Autoriser le trafic HTTP** et **Autoriser le trafic HTTPS**.
   - Créez, puis attendez que la machine soit verte.
3. **Envoi du projet** : cliquez sur **SSH** en face de la machine (une console s'ouvre dans le navigateur),
   puis menu ⚙ / « Importer un fichier » → choisissez `veille2027.zip`.
4. **Installation** (dans la console SSH) :
   ```bash
   sudo apt-get update && sudo apt-get install -y unzip
   unzip veille2027.zip && cd veille2027
   sudo VEILLE_ENV_TEMPLATE=deploy/gcp/env.gcp bash deploy/install.sh
   nano .env        # renseignez VEILLE_ADMIN_PASSWORD (12 caractères min.), Ctrl+O, Entrée, Ctrl+X
   sudo bash deploy/install.sh
   ```
   La seconde exécution installe Docker, construit la plateforme (10 à 15 minutes sur cette petite machine)
   et affiche l'adresse : `https://34-xx-xx-xx.sslip.io` (votre IP publique, certificat HTTPS automatique).
5. **Connexion** : ouvrez l'adresse, connectez-vous avec `admin` et votre mot de passe, puis retirez
   `VEILLE_ADMIN_PASSWORD` du fichier `.env`.
6. **Contrôle des sources** :
   ```bash
   sudo docker compose exec worker python -m app.cli check-sources
   ```

## Bon à savoir

- **N'arrêtez pas la machine** : son adresse IP publique peut changer au redémarrage. Si c'est le cas,
  relancez `sudo bash deploy/install.sh` : l'adresse sslip.io est recalculée.
- Avec un nom de domaine à vous, mettez-le dans `DOMAIN=` du fichier `.env` et relancez le script.
- Mise à jour : envoyez la nouvelle archive, décompressez-la par-dessus (le dossier `data/` et `.env` sont
  conservés), puis `sudo docker compose up -d --build`.
- Journaux : `sudo docker compose logs -f worker`.
