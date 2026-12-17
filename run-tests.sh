#!/bin/sh
# Lance les tests unitaires de chaque service dans Docker (aucun SDK à installer).
# Convention : chaque Dockerfile a une étape "test" qui exécute ses tests pendant la construction (RUN) :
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
  # --no-cache-filter test : les tests sont toujours rejoués, même si le code n'a pas changé
  if docker build --progress=plain --target test --no-cache-filter test "$svc"; then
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
