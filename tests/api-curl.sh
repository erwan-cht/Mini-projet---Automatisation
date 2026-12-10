#!/usr/bin/env bash
# Vérifie l'API publique de l'application démarrée (docker compose up).
# Usage : bash tests/api-curl.sh            (BASE_URL pour une autre adresse)
set -u
cd "$(dirname "$0")" || exit 1

API="${BASE_URL:-http://localhost:8080}/api"
BODY="$(mktemp)"
BIG="$(mktemp)"
trap 'rm -f "$BODY" "$BIG"' EXIT
failures=0
created=()

# check <description> <code attendu> <texte attendu ou ""> <arguments curl...>
check() {
    local name="$1" expected="$2" contains="$3" code
    shift 3
    code="$(curl -sS -o "$BODY" -w '%{http_code}' --max-time 40 "$@")"
    if [ "$code" = "$expected" ] && { [ -z "$contains" ] || grep -qF -- "$contains" "$BODY"; }; then
        echo "OK     $code  $name"
    else
        echo "ECHEC  $code (attendu $expected)  $name : $(head -c 200 "$BODY")"
        failures=$((failures + 1))
    fi
}

last_id() {
    grep -o '"id":[0-9]*' "$BODY" | head -n 1 | cut -d: -f2
}

json() {
    printf '%s\n' -H 'Content-Type: application/json' -d "$1"
}

echo "--- Scénarios nominaux"
check "santé" 200 '"ok"' "$API/health"
check "image d'un QR code" 201 '"QRCODE"' -F 'file=@data/qr.png' "$API/scan/image"
created+=("$(last_id)")
check "image d'un EAN13" 201 '"4006381333931"' -F 'file=@data/ean13.png' "$API/scan/image"
created+=("$(last_id)")
mapfile -t args < <(json '{"value":" 4006381 333931 "}')
check "saisie d'un EAN13" 201 '"4006381333931"' "${args[@]}" "$API/scan/value"
id="$(last_id)"
check "historique" 200 '"createdAt"' "$API/scans?limit=5"
check "lecture d'un scan" 200 '"saisie"' "$API/scans/$id"
check "lecture répétée (cache)" 200 '"saisie"' "$API/scans/$id"
check "recherche par texte et type" 200 'u-picardie' "$API/scans?q=U-PICARDIE&type=QRCODE"
mapfile -t args < <(json '{"type":"QRCODE","value":"modifie par api-curl"}')
check "modification" 200 'modifie par api-curl' -X PUT "${args[@]}" "$API/scans/$id"
check "relecture après modification" 200 'modifie par api-curl' "$API/scans/$id"
check "suppression" 204 "" -X DELETE "$API/scans/$id"

echo "--- Erreurs"
check "scan supprimé" 404 '"error"' "$API/scans/$id"
check "suppression répétée" 404 '"error"' -X DELETE "$API/scans/$id"
mapfile -t args < <(json '{"value":"   "}')
check "valeur vide" 400 '"error"' "${args[@]}" "$API/scan/value"
mapfile -t args < <(json '{"value":"4006381333932"}')
check "clé EAN13 fausse" 422 '"error"' "${args[@]}" "$API/scan/value"
mapfile -t args < <(json 'pas du json')
check "JSON invalide" 400 '"error"' "${args[@]}" "$API/scan/value"
check "fichier absent" 400 '"error"' -X POST "$API/scan/image"
check "fichier qui n'est pas une image" 400 '"error"' -F 'file=@api-curl.sh' "$API/scan/image"
check "image sans code" 422 '"error"' -F 'file=@data/blank.png' "$API/scan/image"
head -c 12000000 /dev/zero > "$BIG"
check "fichier trop volumineux" 413 '"error"' -F "file=@$BIG" "$API/scan/image"
check "paramètre limit invalide" 400 '"error"' "$API/scans?limit=0"
check "recherche sur un type inconnu" 400 '"error"' "$API/scans?type=UPC"
mapfile -t args < <(json '{"type":"EAN13","value":"4006381333932"}')
check "modification avec une clé EAN13 fausse" 422 '"error"' -X PUT "${args[@]}" "$API/scans/1"
mapfile -t args < <(json '{"type":"QRCODE","value":"x"}')
check "modification d'un scan inexistant" 404 '"error"' -X PUT "${args[@]}" "$API/scans/999999"
mapfile -t args < <(json '{"value":"x"}')
check "modification sans type" 400 '"error"' -X PUT "${args[@]}" "$API/scans/1"
check "route inconnue" 404 '"error"' "$API/inconnu"

# Ménage : supprime les scans créés par ce script.
for scan in "${created[@]}"; do
    [ -n "$scan" ] && curl -sS -o /dev/null -X DELETE "$API/scans/$scan"
done

echo
if [ "$failures" -eq 0 ]; then
    echo "Tous les scénarios sont conformes."
else
    echo "$failures scénario(s) en échec."
    exit 1
fi
