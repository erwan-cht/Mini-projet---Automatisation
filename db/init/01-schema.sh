#!/bin/sh
# Exécuté par l'image postgres uniquement au premier démarrage (volume vide).
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v da_user="$DA_DB_USER" -v da_pass="$DA_DB_PASSWORD" <<'EOSQL'
CREATE TABLE IF NOT EXISTS scans (
    id         SERIAL PRIMARY KEY,
    code_type  VARCHAR(10) NOT NULL CHECK (code_type IN ('EAN13', 'QRCODE')),
    code_value TEXT        NOT NULL CHECK (length(code_value) BETWEEN 1 AND 2000),
    source     VARCHAR(10) NOT NULL CHECK (source IN ('image', 'saisie')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_scans_created_at ON scans (created_at DESC);

-- Compte dédié au data-access : droits minimaux, pas de DDL, pas superuser.
CREATE ROLE :"da_user" LOGIN PASSWORD :'da_pass';
GRANT CONNECT ON DATABASE :"DBNAME" TO :"da_user";
GRANT USAGE ON SCHEMA public TO :"da_user";
GRANT SELECT, INSERT, DELETE ON scans TO :"da_user";
-- Mise à jour limitée aux colonnes modifiables (ni id, ni source, ni date).
GRANT UPDATE (code_type, code_value) ON scans TO :"da_user";
GRANT USAGE, SELECT ON SEQUENCE scans_id_seq TO :"da_user";

-- Données d'initialisation
INSERT INTO scans (code_type, code_value, source) VALUES
    ('EAN13', '4006381333931', 'saisie'),
    ('QRCODE', 'https://www.u-picardie.fr', 'saisie');
EOSQL
