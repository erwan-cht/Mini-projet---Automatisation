# Mini-projet R5.A.7 : lecteur QR / EAN13

Application web qui décode un QR code ou un code EAN13, depuis une image ou une saisie, et conserve l'historique des scans.

## Prérequis

- Docker avec Docker Compose v2 (Docker Desktop sous Windows et macOS)
- Port 8080 libre sur le poste

Aucune installation de Python, .NET ou Node n'est nécessaire.

## Lancement

```bash
cp .env.example .env      # puis remplacer les valeurs "changeme"
docker compose up --build
```

Application : <http://localhost:8080>

## Arrêt

```bash
docker compose down       # les données sont conservées dans le volume
docker compose down -v    # supprime aussi les données
```

Le script d'initialisation de la base ne s'exécute que sur un volume vide : après un changement de mot de passe dans `.env`, utiliser `docker compose down -v`.

## Services

| Service | Rôle | Technologie | Port interne | Réseaux |
|---|---|---|---|---|
| `ihm` | Page web et proxy, seul point d'entrée (8080) | HTML/JS, nginx | 80 | edge, front |
| `ambassador` | API publique `/api`, orchestration, erreurs | Python, FastAPI | 8000 | front, back |
| `decode` | Lecture et normalisation des codes | Python, FastAPI, zxing-cpp | 8001 | back |
| `data-access` | Seul accès à la base | C#, ASP.NET Core | 8080 | back, data |
| `cache` | Cache des lectures | Redis | 6379 | data |
| `db` | Stockage persistant | PostgreSQL | 5432 | data |

Réseaux : `edge` (ihm seule, sert à publier 8080) ; `front`, `back`, `data` sont internes (sans accès Internet).
L'IHM ne partage aucun réseau avec `data-access`, `db` ou `cache`.

Le détail des routes, des codes de retour et des variables est dans [docs/contrat-api.md](docs/contrat-api.md).

## API publique

| Méthode | URL | Entrée |
|---|---|---|
| POST | `/api/scan/image` | champ multipart `file` (PNG ou JPEG, 10 Mo maximum) |
| POST | `/api/scan/value` | `{"value": "4006381333931"}` |
| GET | `/api/scans?limit=20` | limite de 1 à 100 |
| GET | `/api/scans/{id}` | |
| DELETE | `/api/scans/{id}` | |
| GET | `/api/health` | |

```bash
curl -F "file=@tests/data/qr.png" http://localhost:8080/api/scan/image
curl -H "Content-Type: application/json" -d '{"value":"4006381333931"}' http://localhost:8080/api/scan/value
curl http://localhost:8080/api/scans
```

## Tests

Tests unitaires de tous les services, exécutés dans des conteneurs (C#, Python, JS) :

```bash
sh run-tests.sh              # ou un seul service : sh run-tests.sh decode
```

Scénarios de bout en bout, application démarrée (Bash ; Git Bash sous Windows) :

```bash
bash tests/api-curl.sh
```

Le script vérifie les cas normaux et les erreurs : valeur vide, clé EAN13 fausse, fichier absent, non conforme, sans code ou trop volumineux, scan inexistant.

Robustesse et isolation (pannes, redémarrage, persistance, réseaux, secrets), application démarrée :

```bash
sh tests/robustesse.sh
```

Détail des scénarios et résultats : [docs/tests-robustesse.md](docs/tests-robustesse.md).
