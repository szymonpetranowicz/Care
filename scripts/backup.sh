#!/bin/sh
# Kopia zapasowa Care: zrzut bazy (pg_dump, format custom) + przyrostowa kopia zdjęć.
#   sh /backup.sh once   – jednorazowo
#   sh /backup.sh loop   – co BACKUP_INTERVAL_HOURS godzin (domyślnie 24), stare zrzuty po BACKUP_KEEP_DAYS dniach
set -eu

KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
INTERVAL_HOURS="${BACKUP_INTERVAL_HOURS:-24}"

run_once() {
  mkdir -p /backups/db /backups/photos
  ts="$(date +%Y-%m-%d_%H%M)"
  pg_dump -Fc -f "/backups/db/care-$ts.dump.part"
  mv "/backups/db/care-$ts.dump.part" "/backups/db/care-$ts.dump"
  # zdjęcia są nazwane po hashu treści – wystarczy dokopiować nowe
  cp -R -u /photos/. /backups/photos/ 2>/dev/null || true
  find /backups/db -name 'care-*.dump' -mtime +"$KEEP_DAYS" -delete
  echo "$(date '+%F %T') kopia gotowa: db/care-$ts.dump"
}

case "${1:-once}" in
  loop)
    while true; do
      run_once || echo "$(date '+%F %T') BŁĄD kopii zapasowej" >&2
      sleep $((INTERVAL_HOURS * 3600))
    done
    ;;
  *) run_once ;;
esac
