# J7 - Validation et robustesse

Deux niveaux de tests :

| Niveau | Commande | Contenu |
|---|---|---|
| Tests unitaires | `sh run-tests.sh` | étape `test` de chaque Dockerfile, tests exécutés pendant la construction (`RUN`, rejoués à chaque fois avec `--no-cache-filter test`) : `dotnet test` (data-access), `pytest` (decode, ambassador), `node --test` (ihm) |
| Robustesse / isolation | `docker compose up -d` puis `sh tests/robustesse.sh` | scénarios ci-dessous, joués automatiquement sur la pile réelle |
| Bout en bout (API publique) | `docker compose up -d` puis `bash tests/api-curl.sh` | 26 scénarios via http://localhost:8080 : nominal, recherche, modification et erreurs (400, 404, 413, 422) |

Les services internes n'étant **pas publiés** sur l'hôte, `tests/robustesse.sh` les interroge depuis un conteneur
`curl` jetable branché sur le réseau interne `back` (exactement la position de l'ambassador).
Le script affiche `OK` / `KO` par scénario et se termine en erreur s'il y a un `KO`.

## Scénarios et résultats (17/12/2026, pile complète : robustesse 45/45, api-curl 26/26, tests unitaires 122/122)

### 1. Scénario nominal (data-access)
| Scénario | Attendu | Résultat |
|---|---|---|
| `GET /health` | 200 | OK |
| `POST /scans` EAN13 valide | 201 + id | OK |
| `GET /scans/{id}` | 200 | OK |
| `PUT /scans/{id}` | 200 | OK |
| Recherche `?q=ROBUSTESSE` (insensible à la casse) | scan trouvé | OK |
| Swagger `/swagger` | 200 | OK |

### 2. Données invalides
| Scénario | Attendu | Résultat |
|---|---|---|
| EAN13 de 12 chiffres | 400 + message | OK |
| Type inconnu (`UPC`) / source inconnue | 400 | OK |
| Corps non JSON | 400 | OK |
| Valeur > 2000 caractères | 400 | OK |
| Recherche avec type inconnu | 400 | OK |
| Id inexistant / non numérique | 404 | OK |
| Injection SQL dans `q` (`'; DROP TABLE scans;--`) | traitée comme du texte, table intacte | OK (requêtes paramétrées) |

### 3. Cache
| Scénario | Attendu | Résultat |
|---|---|---|
| 2e lecture d'un même scan | `X-Cache: HIT` | OK |
| Lecture après `PUT` | `X-Cache: MISS` + nouvelle valeur | OK (invalidation) |

### 4. Service indisponible
| Scénario | Attendu | Résultat |
|---|---|---|
| Redis arrêté | l'API répond (lecture en base), `/health` indique `cache: indisponible` | OK |
| PostgreSQL arrêté | 503 + `{"error":"Base de données indisponible"}` en ~1 s | OK |
| PostgreSQL arrêté | healthcheck data-access en 503 | OK |
| PostgreSQL arrêté | exception Npgsql visible dans `docker compose logs data-access` | OK |
| PostgreSQL relancé | reprise automatique, sans redémarrer data-access | OK |

Constat corrigé pendant les tests : base arrêtée, le data-access mettait 5 à 10 s à répondre 503
(le nom DNS `db` n'existe plus et le résolveur Linux attend 5 s par tentative).
Correctifs : délai de connexion Npgsql à 3 s, et `dns_opt: [timeout:1, attempts:1]` sur data-access
=> réponse 503 en ~1 s, ce qui évite d'épuiser le délai d'attente de l'ambassador.

### 5. Arrêt / redémarrage / persistance
| Scénario | Attendu | Résultat |
|---|---|---|
| Processus data-access tué (`kill 1`) | relancé par Docker seul (`restart: unless-stopped`) | OK |
| `docker compose down` puis `up` (sans `-v`) | les scans sont toujours présents (volume `db-data`) | OK |

### 6. Isolation réseau
| Depuis le réseau | Vers | Attendu | Résultat |
|---|---|---|---|
| `data` | `db:5432` | joignable (contrôle positif) | OK |
| `back` (ambassador) | `db`, `cache` | injoignable | OK |
| `back`, `data` | Internet | injoignable (réseaux `internal`) | OK |
| `front` (ihm) | `data-access`, `db`, Internet | injoignable | OK |
| hôte | ports publiés | seul `ihm` (8080) | OK |

### 7. Secrets et durcissement
| Scénario | Attendu | Résultat |
|---|---|---|
| `.env` versionné ? | non | OK |
| Mot de passe de `.env` présent dans un fichier versionné ? | non | OK |
| Utilisateur du data-access | `app` (non-root) | OK |
| Écriture dans `/app` du data-access | refusée (`read_only`) | OK |
| Compte PostgreSQL du data-access : `DROP TABLE`, `UPDATE source` | refusés | OK (testé en J1) |

### 8. Bout en bout via `http://localhost:8080`
Joué automatiquement par le script dès que le service `ihm` tourne :
IHM servie (200), `/api/health` via le proxy (200), saisie d'un EAN13 valide (201), EAN13 à clé fausse (422) : OK.

### 9. Constats de l'intégration (corrigés)
| Constat | Cause | Correctif |
|---|---|---|
| `decode` arrêté | l'ambassador répond 503 en moins de 10 ms, l'historique reste consultable | comportement attendu |
| QR de 1500 emojis refusé avec « service indisponible » (503) | decode et PostgreSQL comptent 1500 caractères, data-access comptait 3000 unités UTF-16 : 400, traduit en 503 par l'ambassador | data-access compte en caractères Unicode (`EnumerateRunes`), test unitaire ajouté |
| Première requête après un redémarrage de PostgreSQL : 503 (test instable, 1 échec sur 5) | les connexions gardées en réserve par Npgsql sont coupées par le redémarrage (`57P01`) | à la première erreur PostgreSQL, la réserve est vidée (`db.Clear()`) et une lecture (GET) est rejouée une fois ; une écriture n'est jamais rejouée (risque de doublon). 5 redémarrages : 0 échec |
| Caractère nul `\0` | refusé par PostgreSQL, d'où un faux « base indisponible » | refusé dès la validation (400) |
| IHM `unhealthy` | healthcheck du compose sur `localhost` (IPv6 `::1`) alors que nginx n'écoute qu'en IPv4 | healthchecks des Dockerfiles conservés (`127.0.0.1`), doublons du compose retirés |
| `run-tests.sh` vert sans exécuter les tests Python/JS | tests lancés au `docker run`, le script ne faisait que `docker build` | convention unique : tests en `RUN` dans l'étape `test` de chaque Dockerfile, le script fait `docker build --target test --no-cache-filter test` |
