#!/bin/sh
# J7 - Tests de robustesse et d'isolation, sur la pile lancée normalement (docker compose up -d).
# Les services internes ne sont pas publiés : on les interroge depuis un conteneur curl jetable
# branché sur le réseau interne concerné. Résultats documentés dans docs/tests-robustesse.md.
# Usage : sh tests/robustesse.sh
cd "$(dirname "$0")/.." || exit 1

P=r5a7
CURL_IMG=curlimages/curl:8.17.0
pass=0; fail=0

ok()  { pass=$((pass+1)); echo "  OK   $1"; }
ko()  { fail=$((fail+1)); echo "  KO   $1"; }
check() { # check "<description>" <attendu> <obtenu>
  if [ "$2" = "$3" ]; then ok "$1"; else ko "$1 (attendu $2, obtenu $3)"; fi
}
has_net() { docker network inspect "${P}_$1" >/dev/null 2>&1; }
running() { [ -n "$(docker compose ps -q --status running "$1" 2>/dev/null)" ]; }
wait_healthy() { docker compose up -d --wait "$@" >/dev/null 2>&1; }

# Client HTTP placé sur le réseau "back" (comme l'ambassador) : il voit data-access, pas la base.
docker rm -f r5a7-probe >/dev/null 2>&1
docker run -d --name r5a7-probe --network "${P}_back" --entrypoint sleep "$CURL_IMG" 900 >/dev/null || {
  echo "Pile non démarrée ? Lancer d'abord : docker compose up -d"; exit 1; }
trap 'docker rm -f r5a7-probe >/dev/null 2>&1' EXIT
DA=http://data-access:8080
# code HTTP seul
code() { docker exec r5a7-probe curl -s -o /dev/null -w '%{http_code}' -m 5 "$@"; }
# corps seul
body() { docker exec r5a7-probe curl -s -m 5 "$@"; }
header() { docker exec r5a7-probe curl -s -o /dev/null -D - -m 5 "$1" | tr -d '\r' | sed -n "s/^$2: //Ip"; }
J='Content-Type: application/json'

echo "== 1. API data-access (scénario nominal)"
check "GET /health" 200 "$(code $DA/health)"
NEW=$(body -X POST $DA/scans -H "$J" -d '{"type":"EAN13","value":"4006381333931","source":"saisie"}')
ID=$(echo "$NEW" | sed -n 's/.*"id":\([0-9]*\).*/\1/p')
[ -n "$ID" ] && ok "POST /scans -> id $ID" || ko "POST /scans ($NEW)"
check "GET /scans/$ID" 200 "$(code $DA/scans/$ID)"
check "PUT /scans/$ID" 200 "$(code -X PUT $DA/scans/$ID -H "$J" -d '{"type":"QRCODE","value":"robustesse ok"}')"
check "recherche ?q=ROBUSTESSE trouve le scan" 1 "$(body "$DA/scans?q=ROBUSTESSE" | grep -c "\"id\":$ID,")"
check "Swagger disponible" 200 "$(code $DA/swagger/index.html)"

echo "== 2. Données invalides (doivent être refusées proprement)"
check "EAN13 de 12 chiffres"       400 "$(code -X POST $DA/scans -H "$J" -d '{"type":"EAN13","value":"400638133393","source":"saisie"}')"
check "type inconnu"               400 "$(code -X POST $DA/scans -H "$J" -d '{"type":"UPC","value":"x","source":"saisie"}')"
check "source inconnue"            400 "$(code -X POST $DA/scans -H "$J" -d '{"type":"QRCODE","value":"x","source":"web"}')"
check "corps non JSON"             400 "$(code -X POST $DA/scans -H "$J" -d 'pas du json')"
LONG=$(head -c 2001 /dev/zero | tr '\0' a)
check "valeur > 2000 caractères"   400 "$(code -X POST $DA/scans -H "$J" -d "{\"type\":\"QRCODE\",\"value\":\"$LONG\",\"source\":\"saisie\"}")"
check "recherche type inconnu"     400 "$(code "$DA/scans?type=UPC")"
check "id inexistant"              404 "$(code $DA/scans/999999)"
check "id non numérique"           404 "$(code $DA/scans/abc)"
check "injection SQL dans q (traitée comme du texte)" 200 "$(code "$DA/scans?q=%27%3B%20DROP%20TABLE%20scans%3B--")"
check "table toujours présente après tentative d'injection" 200 "$(code $DA/scans)"

echo "== 3. Cache"
code $DA/scans/$ID >/dev/null
check "2e lecture servie par le cache" HIT "$(header $DA/scans/$ID X-Cache)"
code -X PUT $DA/scans/$ID -H "$J" -d '{"type":"QRCODE","value":"modifie"}' >/dev/null
check "après PUT, cache invalidé" MISS "$(header $DA/scans/$ID X-Cache)"
check "après PUT, nouvelle valeur lue" 1 "$(body $DA/scans/$ID | grep -c '"value":"modifie"')"

echo "== 4. Service indisponible"
docker compose stop cache >/dev/null 2>&1
check "cache arrêté : l'API répond toujours" 200 "$(code $DA/scans)"
check "cache arrêté : /health le signale" 1 "$(body $DA/health | grep -c '"cache":"indisponible"')"
wait_healthy cache
docker compose stop db >/dev/null 2>&1
check "base arrêtée : 503 explicite" 503 "$(code $DA/scans/999999)"
check "base arrêtée : message d'erreur JSON" 1 "$(body $DA/scans/999999 | grep -c 'Base de données indisponible')"
check "base arrêtée : healthcheck en 503" 503 "$(code $DA/health)"
check "erreur base visible dans les logs" 1 "$(docker compose logs --since 1m data-access 2>&1 | grep -c -m1 Npgsql)"
wait_healthy db
check "base relancée : reprise sans redémarrer data-access" 200 "$(code $DA/scans/$ID)"

echo "== 5. Redémarrage automatique et persistance"
docker compose exec -T data-access sh -c 'kill 1' >/dev/null 2>&1
# On n'appelle pas "compose up" ici : c'est Docker seul (politique restart) qui doit relancer le service.
r=000; i=0; while [ "$r" != 200 ] && [ $i -lt 30 ]; do sleep 1; i=$((i+1)); r=$(code $DA/health); done
check "data-access tué : relancé automatiquement par Docker (restart: unless-stopped)" 200 "$r"
STARTED=$(docker compose ps --services --status running | tr '\n' ' ')
docker rm -f r5a7-probe >/dev/null               # sinon le réseau back ne peut pas être supprimé
docker compose down >/dev/null 2>&1              # sans -v : le volume est conservé
docker compose up -d --wait $STARTED >/dev/null 2>&1
docker run -d --name r5a7-probe --network "${P}_back" --entrypoint sleep "$CURL_IMG" 900 >/dev/null
check "après down/up, le scan $ID existe toujours" 200 "$(code $DA/scans/$ID)"
code -X DELETE $DA/scans/$ID >/dev/null

echo "== 6. Isolation réseau"
# reach <réseau> <hôte:port> -> "joignable" ou "injoignable" (DNS inconnu, refus ou délai = injoignable)
reach() {
  docker run --rm --network "${P}_$1" "$CURL_IMG" -s -o /dev/null -m 3 "http://$2" >/dev/null 2>&1
  case $? in 6|7|28) echo injoignable ;; *) echo joignable ;; esac
}
check "data  -> db (contrôle positif)"     joignable   "$(reach data db:5432)"
check "back  -> db"                        injoignable "$(reach back db:5432)"
check "back  -> cache"                     injoignable "$(reach back cache:6379)"
check "back  -> Internet"                  injoignable "$(reach back example.com)"
check "data  -> Internet"                  injoignable "$(reach data example.com)"
if has_net front; then
  check "front -> data-access"             injoignable "$(reach front data-access:8080)"
  check "front -> db"                      injoignable "$(reach front db:5432)"
  check "front -> Internet"                injoignable "$(reach front example.com)"
else
  echo "  --   réseau front absent (ihm/ambassador pas encore livrés), tests front ignorés"
fi
PUBLISHED=$(docker compose ps --format '{{.Service}} {{.Ports}}' | grep -- '->' | grep -v '^ihm ' | cut -d' ' -f1 | tr '\n' ' ')
check "aucun port publié hors ihm" "" "$PUBLISHED"

echo "== 7. Secrets"
check ".env non versionné" 0 "$(git ls-files .env | wc -l | tr -d ' ')"
LEAK=0
for v in $(grep -E '_PASSWORD=' .env | cut -d= -f2); do
  git grep -qF -- "$v" -- ':!.env.example' && LEAK=1
done
check "aucun mot de passe de .env présent dans le code versionné" 0 "$LEAK"
check "data-access tourne en non-root" app "$(docker compose exec -T data-access id -un | tr -d '\r')"
check "data-access en système de fichiers lecture seule" 1 "$(docker compose exec -T data-access sh -c 'touch /app/x 2>&1' | grep -c 'Read-only')"

echo "== 8. Bout en bout via http://localhost:8080"
if running ihm; then
  check "IHM servie sur 8080"  200 "$(curl -s -o /dev/null -w '%{http_code}' -m 5 http://localhost:8080/)"
  check "API via le proxy"     200 "$(curl -s -o /dev/null -w '%{http_code}' -m 5 http://localhost:8080/api/health)"
  check "saisie EAN13 via 8080" 201 "$(curl -s -o /dev/null -w '%{http_code}' -m 5 -X POST http://localhost:8080/api/scan/value -H "$J" -d '{"value":"4006381333931"}')"
  check "EAN13 à clé fausse refusé" 422 "$(curl -s -o /dev/null -w '%{http_code}' -m 5 -X POST http://localhost:8080/api/scan/value -H "$J" -d '{"value":"4006381333932"}')"
else
  echo "  --   ihm non démarrée, tests bout en bout ignorés"
fi

echo
echo "Résultat : $pass OK, $fail KO"
[ "$fail" -eq 0 ]
