#!/bin/sh
# Uruchamiany przez obraz nginx przy starcie (/docker-entrypoint.d).
# Gdy ustawiono CARE_PASSWORD – cały UI i API za hasłem (HTTP Basic). Bez niego – dostęp otwarty.
set -eu

if [ -n "${CARE_PASSWORD:-}" ]; then
  printf '%s:{PLAIN}%s\n' "${CARE_USER:-care}" "$CARE_PASSWORD" > /etc/nginx/care.htpasswd
  chgrp nginx /etc/nginx/care.htpasswd   # plik czytają procesy robocze nginx (użytkownik nginx)
  chmod 640 /etc/nginx/care.htpasswd
  printf 'auth_basic "Care";\nauth_basic_user_file /etc/nginx/care.htpasswd;\n' > /etc/nginx/care-auth.conf
  echo "Care: logowanie hasłem włączone (użytkownik: ${CARE_USER:-care})"
else
  : > /etc/nginx/care-auth.conf
  echo "Care: UWAGA – brak CARE_PASSWORD, dostęp bez hasła"
fi
