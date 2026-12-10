# J0 - Contrat d'interface

## Services Docker

| Service (nom DNS) | Techno | Image de base | Port interne | Réseaux | Publié sur l'hôte |
|---|---|---|---|---|---|
| `ihm` | HTML/JS + nginx (proxy) | `nginx:alpine` | 80 | front | **8080 -> 80** (seul port publié) |
| `ambassador` | Python / FastAPI | `python:3.13-slim` | 8000 | front, back | non |
| `decode` | Python / FastAPI + zbar | `python:3.13-slim` | 8001 | back | non |
| `data-access` | C# / ASP.NET Core | `mcr.microsoft.com/dotnet/aspnet:10.0-alpine` | 8080 | back, data | non |
| `cache` | Redis | `redis:8-alpine` | 6379 | data | non |
| `db` | PostgreSQL | `postgres:17-alpine` | 5432 | data | non |

Réseaux : `front` (navigateur -> proxy -> ambassador), `back` (interne : ambassador -> decode / data-access),
`data` (interne : data-access -> db / cache). L'IHM n'est sur aucun réseau commun avec `db` ou `cache`.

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
| POST | `/api/scan/image` | multipart `file` (PNG/JPG) | `Scan` | 201, 400 fichier absent/invalide, 422 aucun code détecté, 503 service indisponible |
| POST | `/api/scan/value` | `{"value": "4006381333931"}` | `Scan` | 201, 400 valeur vide, 422 EAN13 invalide, 503 |
| GET | `/api/scans?limit=20` | - | `[Scan]` | 200, 503 |
| GET | `/api/scans/{id}` | - | `Scan` | 200, 404, 503 |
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
| POST | `/decode` | multipart `file` | `{"type","value"}` (premier code trouvé) | 200, 400, 422 |
| POST | `/normalize` | `{"value"}` | `{"type","value"}` | 200, 400, 422 |
| GET | `/health` | - | `{"status":"ok"}` | 200 |

Normalisation : suppression des espaces / caractères de contrôle ; 13 chiffres => EAN13 avec contrôle de la clé ;
sinon QRCODE (texte, 2000 caractères max).

## API interne - `data-access` (port 8080, Swagger sur `/swagger`)

| Méthode | Route | Entrée | Sortie | Codes |
|---|---|---|---|---|
| POST | `/scans` | `{"type","value","source"}` | `Scan` | 201, 400 |
| GET | `/scans?limit=20` | - | `[Scan]` | 200 |
| GET | `/scans/{id}` | - | `Scan` | 200, 404 |
| DELETE | `/scans/{id}` | - | - | 204, 404 |
| GET | `/health` | - | `{"status":"ok"}` | 200 / 503 si DB injoignable |

### Stratégie de cache (Redis)
- `GET /scans/{id}` : lecture d'abord dans le cache (clé `scan:{id}`), sinon en base puis mise en cache (TTL `CACHE_TTL_SECONDS`).
- `GET /scans` : les 100 derniers scans sont mis en cache sous une seule clé `scans:recent`, puis découpés selon `limit`.
- Invalidation : `POST` et `DELETE` suppriment la clé `scans:recent` ; `DELETE` supprime aussi `scan:{id}`.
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
