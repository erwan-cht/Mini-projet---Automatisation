# J0 - Contrat d'interface

## Services Docker

| Service (nom DNS) | Techno | Image de base | Port interne | Réseaux | Publié sur l'hôte |
|---|---|---|---|---|---|
| `ihm` | HTML/JS + nginx (proxy) | `nginx:alpine` | 80 | edge, front | **8080 -> 80** (seul port publié) |
| `ambassador` | Python / FastAPI | `python:3.13-slim` | 8000 | front, back | non |
| `decode` | Python / FastAPI + zxing-cpp | `python:3.13-slim` | 8001 | back | non |
| `data-access` | C# / ASP.NET Core | `mcr.microsoft.com/dotnet/aspnet:10.0-alpine` | 8080 | back, data | non |
| `cache` | Redis | `redis:8-alpine` | 6379 | data | non |
| `db` | PostgreSQL | `postgres:17-alpine` | 5432 | data | non |

Réseaux : `edge` (ihm seule, non interne : sert uniquement à publier 8080), `front` (interne : ihm -> ambassador),
`back` (interne : ambassador -> decode / data-access),
`data` (interne : data-access -> db / cache). Aucun service applicatif n'a accès à Internet ; l'IHM ne partage aucun réseau avec data-access, `db` ou `cache`.

Contraintes compose pour les images Python et IHM (voir `docker-compose.yml`) :
- `decode` et `ambassador` tournent en `read_only` (seul `/tmp` est inscriptible), `cap_drop: ALL`, utilisateur non-root conseillé.
- healthchecks : `decode` -> `GET http://localhost:8001/health`, `ambassador` -> `GET http://localhost:8000/api/health` (le proxy garde le préfixe `/api`), `ihm` -> `GET http://localhost/` avec `wget`.
- `ihm` écoute sur le port 80 du conteneur (publié en 8080 sur l'hôte).

## Flux

```
Navigateur --HTTP :8080--> ihm (nginx)
  /        -> fichiers statiques de l'IHM
  /api/*   -> ambassador:8000
ambassador -> decode:8001       (décodage / normalisation)
ambassador -> data-access:8080  (persistance)
data-access -> cache:6379       (lecture en cache)
data-access -> db:5432          (seul accès PostgreSQL)
```

## API publique - `ambassador` (via `http://localhost:8080/api`)

| Méthode | Route | Entrée | Sortie | Codes |
|---|---|---|---|---|
| POST | `/api/scan/image` | multipart `file` (PNG/JPG) | `Scan` | 201, 400 fichier absent/invalide, 413 fichier > 10 Mo (renvoyé par nginx), 422 aucun code détecté, 503 service indisponible |
| POST | `/api/scan/value` | `{"value": "4006381333931"}` | `Scan` | 201, 400 valeur vide, 422 EAN13 invalide, 503 |
| GET | `/api/scans?limit=20&q=texte&type=EAN13` | - | `[Scan]` (q et type optionnels = recherche) | 200, 400 (type inconnu, limit hors 1..100), 503 |
| GET | `/api/scans/{id}` | - | `Scan` | 200, 404, 503 |
| PUT | `/api/scans/{id}` | `{"type","value"}` | `Scan` | 200, 400, 404, 422, 503 |
| DELETE | `/api/scans/{id}` | - | - | 204, 404, 503 |
| GET | `/api/health` | - | `{"status":"ok"}` | 200 |

Objet `Scan` :
```json
{ "id": 1, "type": "EAN13", "value": "4006381333931", "source": "image", "createdAt": "2026-12-10T10:00:00Z" }
```
`type` ∈ `EAN13 | QRCODE` ; `source` ∈ `image | saisie`.
Erreurs : `{"error": "message lisible"}`.

## API interne - `decode` (port 8001)

| Méthode | Route | Entrée | Sortie | Codes |
|---|---|---|---|---|
| POST | `/decode` | multipart `file` | `{"type","value"}` (premier code trouvé, type renvoyé par zxing-cpp limité à `QRCODE` et `EAN13`) | 200, 400, 422 |
| POST | `/normalize` | `{"value"}` | `{"type","value"}` | 200, 400, 422 |
| GET | `/health` | - | `{"status":"ok"}` | 200 |

Normalisation (`/normalize`, saisie manuelle) : on retire espaces et retours à la ligne ; si le résultat fait 13 chiffres => EAN13 (clé de contrôle vérifiée, 422 sinon) ;
sinon QRCODE et la valeur est conservée **telle quelle** (espaces et retours à la ligne inclus, 2000 caractères max).
Image (`/decode`) : on garde le type détecté par zxing-cpp (un QR de 13 chiffres reste un QR), lecture restreinte aux formats `QRCODE` et `EAN13` (sinon 422).
zxing-cpp plutôt que zbar : zbar déformait les textes accentués (`café` -> `caf矇`).

## API interne - `data-access` (port 8080, Swagger sur `/swagger`)

| Méthode | Route | Entrée | Sortie | Codes |
|---|---|---|---|---|
| POST | `/scans` | `{"type","value","source"}` | `Scan` | 201, 400 |
| GET | `/scans?limit=20&q=texte&type=EAN13` | - | `[Scan]` ; avec q/type : recherche (q = sous-chaîne, insensible à la casse) | 200, 400 |
| GET | `/scans/{id}` | - | `Scan` | 200, 404 |
| PUT | `/scans/{id}` | `{"type","value"}` (source et date non modifiables) | `Scan` | 200, 400, 404 |
| DELETE | `/scans/{id}` | - | - | 204, 404 |
| GET | `/health` | - | `{"status":"ok"}` | 200 / 503 si DB injoignable |

### Stratégie de cache (Redis)
- `GET /scans/{id}` : lecture d'abord dans le cache (clé `scan:{id}`), sinon en base puis mise en cache (TTL `CACHE_TTL_SECONDS`).
- `GET /scans` : les 100 derniers scans sont mis en cache sous une seule clé `scans:recent`, puis découpés selon `limit`.
- Invalidation : `POST`, `PUT` et `DELETE` suppriment la clé `scans:recent` ; `PUT` et `DELETE` suppriment aussi `scan:{id}`.
- Recherche (`q` ou `type`) : pas de cache (`X-Cache: BYPASS`), requête directe en base.
- Si Redis est indisponible, le service lit directement en base (le cache est une optimisation, pas une dépendance forte).
- En-tête de réponse `X-Cache: HIT|MISS` sur les GET pour vérifier le comportement du cache.

## Données stockées (PostgreSQL)

```sql
scans(id SERIAL PK, code_type VARCHAR(10), code_value TEXT, source VARCHAR(10), created_at TIMESTAMPTZ)
```

## Variables d'environnement

| Variable | Utilisée par | Rôle |
|---|---|---|
| `POSTGRES_DB` | db, data-access | Nom de la base |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | db | Compte administrateur (uniquement pour l'init) |
| `DA_DB_USER` / `DA_DB_PASSWORD` | db (init), data-access | Compte dédié au data-access (droits limités à la table) |
| `REDIS_PASSWORD` | cache, data-access | Mot de passe Redis |
| `CACHE_TTL_SECONDS` | data-access | Durée de vie des entrées en cache |
| `DB_HOST` | data-access | `db` |
| `REDIS_HOST` | data-access | `cache:6379` |
| `DECODE_URL` | ambassador | `http://decode:8001` |
| `DATA_ACCESS_URL` | ambassador | `http://data-access:8080` |

## Tests unitaires

Chaque Dockerfile a une étape `test` dont la commande (`CMD`) exécute les tests ; `sh run-tests.sh` à la racine fait,
pour chaque service, `docker build --target test` puis `docker run --rm` :
`data-access` -> `dotnet test`, `decode` / `ambassador` -> `pytest`, `ihm` -> `node --test`
(la logique JS testée doit être dans un module importable sans DOM).
