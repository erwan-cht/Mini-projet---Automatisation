#!/bin/sh
# Lance les tests unitaires de chaque service dans Docker (aucun SDK à installer).
# Convention : chaque Dockerfile possède une étape "test" dont la commande (CMD) exécute les tests :
#   data-access : dotnet test | decode, ambassador : pytest | ihm : node --test
# Usage : sh run-tests.sh            (tous les services)
#         sh run-tests.sh decode     (un seul service)
cd "$(dirname "$0")" || exit 1

services="${*:-data-access decode ambassador ihm}"
failed=""

for svc in $services; do
  if [ ! -f "$svc/Dockerfile" ]; then
    echo "=== $svc : pas de Dockerfile"
    failed="$failed $svc"
    continue
  fi
  echo "=== $svc"
  if docker build -q --target test -t "r5a7-$svc-test" "$svc" >/dev/null && docker run --rm "r5a7-$svc-test"; then
    echo "=== $svc : OK"
  else
    echo "=== $svc : ÉCHEC"
    failed="$failed $svc"
  fi
done

if [ -n "$failed" ]; then
  echo "Tests en échec :$failed"
  exit 1
fi
echo "Tous les tests sont passés."
