# Mini-projet R5.A.7 : lecteur QR / EAN13

Application web qui décode un QR code ou un code EAN13, depuis une image ou une saisie, et conserve les scans. L'historique peut être consulté, filtré, modifié et supprimé.

## Prérequis

- Docker avec Docker Compose v2 (Docker Desktop sous Windows et macOS)
- Port 8080 libre sur le poste
- Pour les scripts de test : un shell `sh`/`bash` avec `curl` (Git Bash sous Windows)

Aucune installation de Python, .NET ou Node n'est nécessaire.

## Lancement

```bash
cp .env.example .env      # puis remplacer toutes les valeurs "changeme"
docker compose up --build
```

Application : <http://localhost:8080>

Le fichier `.env` contient les mots de passe : il n'est pas versionné.

| Variable | Rôle |
|---|---|
| `POSTGRES_DB` | Nom de la base |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | Compte administrateur, utilisé à l'initialisation |
| `DA_DB_USER`, `DA_DB_PASSWORD` | Compte du `data-access`, limité à la table des scans |
| `REDIS_PASSWORD` | Mot de passe du cache |
| `CACHE_TTL_SECONDS` | Durée de vie des entrées en cache (300 par défaut) |

Au premier démarrage, la base est créée avec deux scans d'exemple.

## Arrêt

```bash
docker compose down       # les données sont conservées dans le volume
docker compose down -v    # supprime aussi les données
```

L'initialisation de la base ne s'exécute que sur un volume vide : après un changement de mot de passe de la base dans `.env`, utiliser `docker compose down -v`.

## Services

| Service | Rôle | Technologie | Port interne | Réseaux |
|---|---|---|---|---|
| `ihm` | Page web et proxy, seul point d'entrée (8080) | HTML/JS, nginx | 80 | edge, front |
| `ambassador` | API publique `/api`, orchestration, erreurs | Python, FastAPI | 8000 | front, back |
| `decode` | Lecture et normalisation des codes | Python, FastAPI, zxing-cpp | 8001 | back |
| `data-access` | Seul accès à la base : lecture, écriture, recherche, mise à jour | C#, ASP.NET Core | 8080 | back, data |
| `cache` | Cache des lectures | Redis | 6379 | data |
| `db` | Stockage persistant | PostgreSQL | 5432 | data |

Les réseaux `front`, `back` et `data` sont internes (sans accès à Internet). `edge` ne sert qu'à publier le port 8080. L'IHM ne partage aucun réseau avec `data-access`, `cache` ou `db`.

## API publique

| Méthode | URL | Entrée |
|---|---|---|
| POST | `/api/scan/image` | champ multipart `file` (PNG ou JPEG, 10 Mo maximum) |
| POST | `/api/scan/value` | `{"value": "4006381333931"}` |
| GET | `/api/scans?limit=20&q=texte&type=EAN13` | `limit` de 1 à 100 ; `q` et `type` (`EAN13` ou `QRCODE`) facultatifs |
| GET | `/api/scans/{id}` | |
| PUT | `/api/scans/{id}` | `{"type": "QRCODE", "value": "nouveau texte"}` |
| DELETE | `/api/scans/{id}` | |
| GET | `/api/health` | |

Exemples (Bash) :

```bash
curl -F "file=@tests/data/qr.png" http://localhost:8080/api/scan/image
curl -H "Content-Type: application/json" -d '{"value":"4006381333931"}' http://localhost:8080/api/scan/value
curl "http://localhost:8080/api/scans?type=EAN13"
curl -X PUT -H "Content-Type: application/json" -d '{"type":"QRCODE","value":"corrigé"}' http://localhost:8080/api/scans/1
```

Les erreurs ont la forme `{"error": "message lisible"}`. Les codes de retour et les routes internes sont décrits dans [docs/contrat-api.md](docs/contrat-api.md).

## Tests

Tests unitaires, exécutés dans Docker (l'application n'a pas besoin d'être démarrée) :

```bash
sh run-tests.sh              # les quatre services
sh run-tests.sh ambassador   # un seul service
```

| Service | Outil |
|---|---|
| `data-access` | `dotnet test` |
| `decode`, `ambassador` | `pytest` |
| `ihm` | `node --test` |

Tests de l'application démarrée (`docker compose up -d`) :

```bash
bash tests/api-curl.sh       # API publique : cas normaux et erreurs
sh tests/robustesse.sh       # pannes, persistance, isolation réseau, secrets
```

`robustesse.sh` arrête et redémarre des conteneurs, sans supprimer les données. Les scénarios sont décrits dans [docs/tests-robustesse.md](docs/tests-robustesse.md).

## Swagger (développement uniquement)

Le `data-access` n'est pas publié en fonctionnement normal. Pour consulter son Swagger :

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

Swagger : <http://localhost:5080/swagger> (accessible depuis ce poste seulement).

## Organisation du dépôt

| Chemin | Contenu |
|---|---|
| `ihm/`, `ambassador/`, `decode/`, `data-access/` | Sources, tests et Dockerfile de chaque service |
| `db/init/` | Schéma et compte dédié de la base |
| `tests/` | Scénarios curl et robustesse, images d'exemple |
| `docs/` | Contrat d'interface, DFD technique, notes |

## Dépannage

- **Une autre application s'affiche sur `localhost:8080`** : le navigateur montre une page en cache d'un autre projet. Recharger avec Ctrl+F5.
- **`port is already allocated`** : un autre programme utilise le port 8080, il faut l'arrêter.
