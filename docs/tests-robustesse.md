# J7 - Validation et robustesse

Deux niveaux de tests :

| Niveau | Commande | Contenu |
|---|---|---|
| Tests unitaires | `sh run-tests.sh` | étape `test` du Dockerfile de chaque service : `dotnet test` (data-access), `pytest` (decode, ambassador), `node --test` (ihm) |
| Robustesse / isolation | `docker compose up -d` puis `sh tests/robustesse.sh` | scénarios ci-dessous, joués automatiquement sur la pile réelle |

Les services internes n'étant **pas publiés** sur l'hôte, `tests/robustesse.sh` les interroge depuis un conteneur
`curl` jetable branché sur le réseau interne `back` (exactement la position de l'ambassador).
Le script affiche `OK` / `KO` par scénario et se termine en erreur s'il y a un `KO`.

## Scénarios et résultats (10/12/2026 : 38 OK, 0 KO)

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
| `front` (ihm) | `data-access`, `db`, Internet | injoignable | à rejouer quand ihm/ambassador seront livrés |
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
IHM servie (200), `/api/health` via le proxy (200), saisie d'un EAN13 valide (201), EAN13 à clé fausse (422).
