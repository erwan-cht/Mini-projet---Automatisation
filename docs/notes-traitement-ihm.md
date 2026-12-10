# Notes pour R5A7_NOM_doc.pdf : IHM, ambassador, decode

## Découpage

| Service | Responsabilité | Ce qu'il ne fait pas |
|---|---|---|
| `ihm` | Présentation ; proxy unique vers l'API | Aucune règle métier, aucun accès aux données |
| `ambassador` | Valide, orchestre, traduit les erreurs | Ne décode pas, ne stocke rien |
| `decode` | Lit l'image, vérifie et normalise la valeur | N'appelle aucun autre service, sans état |

L'IHM et le proxy partagent un conteneur : nginx sert des fichiers statiques et relaie `/api`, il n'y a pas de serveur applicatif côté IHM.

## Fonctionnement (image)

1. Le navigateur envoie l'image à `POST /api/scan/image` (port 8080).
2. nginx relaie à `ambassador`.
3. `ambassador` appelle `decode` (`/decode`), qui renvoie `{type, value}`.
4. `ambassador` appelle `data-access` (`POST /scans`) et renvoie le scan créé.

Pour une saisie, l'étape 3 utilise `/normalize`. Une erreur de décodage arrête la chaîne : rien n'est enregistré.

## Règles de normalisation

- 13 chiffres (espaces ignorés) : EAN13, clé de contrôle vérifiée (poids 1 et 3 alternés).
- Sinon : texte de QR code, 2000 caractères maximum ; espaces intérieurs et retours à la ligne conservés.
- Pour une image, le type est celui du symbole lu : un QR contenant 13 chiffres reste un QR.

## Isolation

- Seul `ihm` publie un port (8080).
- `ihm` est sur `edge` (sert uniquement à publier 8080) et `front` : il ne résout ni `decode`, ni `data-access`, ni la base.
- `front`, `back` et `data` sont des réseaux internes, sans accès à l'extérieur : ni l'ambassador ni decode ne peuvent sortir sur Internet.
- `decode` et `ambassador` s'exécutent avec un utilisateur non root. L'image officielle `nginx:alpine` garde son processus principal en root, ses processus de travail ne le sont pas.

## Robustesse

- `ambassador` : connexion limitée à 2 s, réponse à 10 s, une nouvelle tentative seulement si la connexion échoue (une requête déjà reçue n'est jamais rejouée).
- Réponse non conforme au contrat, panne ou code imprévu : 503 avec un message lisible, et une ligne dans les journaux.
- nginx résout `ambassador` par le DNS de Docker à l'exécution : il survit à son redémarrage.
- Limites : fichier de 10 Mo, image de 40 mégapixels, vérifiée avant décompression.
- Le contenu d'un QR code est non fiable : affiché en texte seul, lien proposé uniquement pour `http` et `https`, politique `Content-Security-Policy`.

## Images

- Dockerfiles à plusieurs étapes : les tests et leurs dépendances restent hors de l'image finale.
- Bases officielles : `python:3.13-slim`, `nginx:alpine` ; versions Python figées dans `requirements.txt`.
- `HEALTHCHECK` dans chaque Dockerfile.

## Choix à justifier

- **zxing-cpp plutôt que zbar** : zbar devine l'encodage et a déformé 9 textes accentués sur 14 lors des essais (`café` devenait `caf矇`). zxing-cpp les lit correctement et n'exige aucun paquet système.
- **Le mot « ambassador »** : le motif du cours est un intermédiaire qui gère la communication avec des services distants (délais, nouvelles tentatives, erreurs). Ce service le fait, et ajoute l'orchestration de deux appels.

## Limites connues

- Pas d'authentification ni de limitation de débit.
- Un seul code est retenu par image (le premier trouvé).
- Si l'enregistrement échoue, le résultat du décodage n'est pas affiché.
