# Mediora — Application de rendez-vous médicaux

Application web mobile progressive (PWA) en français, avec serveur Python et base de données SQLite. Elle est utilisable depuis un navigateur sur ordinateur ou téléphone et installable sur l'écran d'accueil sous certaines conditions. Ce n'est pas un APK ni un IPA natif.

**État : prototype fonctionnel de démonstration, pas un produit homologué ou prêt à traiter de vraies données de santé.** Les profils, cabinets et tarifs fournis sont fictifs.

## 1. Démarrer sur Windows

1. Installez Python 3.10 ou supérieur depuis https://www.python.org/downloads/ (cocher « Add Python to PATH »).
2. Décompressez l'archive ZIP.
3. Double-cliquez sur `start.bat` (ou exécutez `python server.py` dans un terminal ouvert dans le dossier).
4. Ouvrez http://127.0.0.1:8000 dans votre navigateur.

Sur Linux/macOS : `python3 server.py` ou `./start.sh`.

Aucune dépendance Python ou Node.js à installer. La base `data/mediora.sqlite3` et les exemples sont créés au premier démarrage. Ne supprimez pas ce fichier si vous souhaitez conserver les réservations de démonstration.

## 2. Comptes de démonstration

| Rôle | Adresse e-mail | Mot de passe |
|---|---|---|
| Patient | patient@mediora.test | Demo2026! |
| Médecin | medecin@mediora.test | Demo2026! |
| Administrateur | admin@mediora.test | Demo2026! |

Les boutons de connexion rapide se trouvent sur la page Connexion. Les identifiants sont publics et ne doivent jamais être utilisés en production.

## 3. Fonctionnalités

- Patient : inscription, connexion, recherche par spécialité, nom et ville, profil de médecin, tarif indicatif en dinars algériens, choix de date et d'heure, confirmation, annulation des rendez-vous futurs, historique et filtres.
- Médecin : tableau de bord, publication de créneaux, consultation des rendez-vous de son cabinet, annulation et statut terminé.
- Administration : indicateurs, création de médecins avec un compte dédié, visualisation et gestion des réservations.
- Base persistante : utilisateurs, médecins, créneaux, rendez-vous et sessions. Les transactions SQLite et un index unique empêchent la réservation simultanée d'un créneau.
- Sécurité de base : mots de passe PBKDF2-SHA256 avec sel individuel, jetons de session aléatoires hachés côté serveur, cookies HttpOnly et SameSite, contrôles d'accès par rôle et propriété, échappement HTML et politique CSP.

## 4. Tester sur un téléphone

Pour tester sur le même réseau Wi-Fi, arrêtez le serveur puis démarrez-le depuis PowerShell :

```powershell
$env:MEDIORA_HOST = '0.0.0.0'
python server.py
```

Identifiez l'adresse IPv4 de l'ordinateur avec `ipconfig`, puis ouvrez `http://ADRESSE_IP:8000` sur le téléphone. Autorisez au besoin le port 8000 sur le pare-feu pour le réseau privé uniquement. Utilisez uniquement des données fictives sur HTTP.

Pour une installation PWA complète, hébergez la plateforme sur un domaine en HTTPS. Sur Android (Chrome), ouvrez le menu puis « Installer l'application » ou « Ajouter à l'écran d'accueil ». Sur iPhone (Safari), utilisez Partager puis « Sur l'écran d'accueil ». Le fonctionnement des réservations exige une connexion au serveur. Le service worker ne met en cache que les ressources statiques, jamais les réponses de l'API.

## 5. Structure

```
mediora/
  server.py           API REST, sécurité de base et modèle SQLite
  public/
    index.html        Page principale
    style.css         Design responsive
    app.js            Navigation, formulaires et appels API
    manifest.json     Configuration PWA
    sw.js             Service worker
    icon*.png/svg     Icônes
  tests/test_api.py    Tests d'intégration
  start.bat           Démarrage Windows
  start.sh            Démarrage Linux/macOS
  Dockerfile          Conteneur de développement/démonstration
  README.md
```

## 6. Vérifications réalisées

Exécuter `python tests/test_api.py`.

Quatre scénarios passés : accès public et refus sans session ; réservation, refus de doublon, annulation et libération du créneau ; création d'un médecin et publication de créneau ; concurrence de deux patients, isolation des accès et déconnexion. Syntaxe Python et JavaScript vérifiée. Le test navigateur de bout en bout a été bloqué par la politique réseau du navigateur de test ; le rendu mobile et l'installation sur appareils physiques restent à vérifier.

## 7. Avant de commercialiser

Cette version ne doit pas recevoir de vrais patients sans une préparation de production. Le serveur HTTP standard Python est destiné au développement, pas à l'exposition directe sur Internet. Prévoir un serveur d'application adapté, TLS, supervision, sauvegardes chiffrées testées, limitation de débit, récupération et vérification des comptes, gestion des changements de mots de passe, audit de sécurité et tests sur appareils. Vérifier les obligations de protection des données et d'hébergement applicables au pays cible, les conditions d'utilisation, la politique de confidentialité et les processus de consentement, conservation et suppression. Vérifier les qualifications des praticiens. Les données doivent rester minimales.

Les notifications e-mail/SMS, paiement en ligne, téléconsultation, gestion des dossiers médicaux, publication sur Google Play/App Store, vérification des médecins et récupération du mot de passe ne sont pas implémentés. Aucune conformité réglementaire ni disponibilité réelle n'est garantie. Les tarifs et la monnaie ont été choisis pour une démonstration en Algérie ; les horaires sont interprétés dans le fuseau local du serveur, à aligner avec le marché cible. La marque « Mediora » est un nom de projet non vérifié juridiquement.

Pour initialiser une **base de test sans exemples**, utiliser un nouveau fichier distinct et ces variables (PowerShell) :

```powershell
$env:MEDIORA_DB = 'data/mediora-vierge.sqlite3'
$env:MEDIORA_DEMO = '0'
$env:MEDIORA_ADMIN_EMAIL = 'admin@example.com'
$env:MEDIORA_ADMIN_PASSWORD = Read-Host 'Mot de passe administrateur (12 caractères minimum)'
python server.py
```

Ne jamais réutiliser une base de démonstration en production : les comptes publics y resteraient. Avec HTTPS, définir `MEDIORA_SECURE_COOKIE=1`. Cette configuration n'est pas à elle seule une mise en production sécurisée.

Docker (démonstration locale) : `docker build -t mediora .` puis `docker run --rm -p 127.0.0.1:8000:8000 -v mediora-data:/app/data mediora`.
