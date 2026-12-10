# Intégration de decode, ambassador et ihm (à supprimer avant le rendu)

## Pour docker-compose.yml

À ajouter sous `services:` :

```yaml
  decode:
    build: ./decode
    restart: unless-stopped
    networks: [back]

  ambassador:
    build: ./ambassador
    restart: unless-stopped
    environment:
      DECODE_URL: http://decode:8001
      DATA_ACCESS_URL: http://data-access:8080
    networks: [front, back]
    depends_on:
      decode:
        condition: service_healthy
      data-access:
        condition: service_healthy

  ihm:
    build: ./ihm
    restart: unless-stopped
    ports: ["8080:80"]
    networks: [front]
    depends_on:
      ambassador:
        condition: service_healthy
```

Et sous `networks:` :

```yaml
  front:
  back:
    internal: true
```

`data-access` doit avoir un healthcheck, sinon `ambassador` ne démarre pas. Les trois autres en ont déjà un dans leur Dockerfile.

## Pour run-tests.sh

```sh
for service in decode ambassador ihm; do
    docker build --target test -t "$service-test" "$service" || exit 1
    docker run --rm "$service-test" || exit 1
done
```

## Points à valider ensemble

1. **Normalisation** : le contrat retire espaces et caractères de contrôle de toute valeur. Le code ne le fait que pour les EAN13, pour ne pas abîmer le texte des QR.
2. **Type d'une image** : celui du symbole lu (un QR de 13 chiffres reste un QR).
3. **zxing-cpp au lieu de zbar** (accents déformés par zbar) : le tableau des services du contrat est à corriger.
4. **413** : un fichier de plus de 11 Mo est refusé par nginx avec ce code, absent du contrat.
5. **limit** : accepté de 1 à 100, sinon 400.
6. **Sujet** : « mise à jour » et « recherche » sont demandées pour le data-access et absentes du contrat.

## Ce que l'ambassador attend du data-access

- JSON `{"id","type","value","source","createdAt"}` (noms exacts, `createdAt` en texte).
- `POST /scans` répond **201**, `DELETE` répond **204**, un identifiant inconnu **404**. Tout autre code est traduit en 503.
- Après intégration : `bash tests/api-curl.sh` doit passer entièrement.
