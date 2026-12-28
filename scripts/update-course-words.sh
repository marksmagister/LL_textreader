#!/usr/bin/env bash
# Run on the server from an account that can read the course and use sudo.
set -euo pipefail
reader=/opt/ll-textreader
course=${1:-/home/noah/projects/study-engine/courses/arabic}

stage=$(mktemp -d /tmp/course-words.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/audio"
cp -- "$course/words.json" "$course/sentences.json" "$stage/"
cp -R -- "$course/audio/words" "$stage/audio/"
sudo chgrp -R llt "$stage"
chmod -R u+rwX,g=rX,o= "$stage"

as_reader() {
  sudo systemd-run --pipe --wait -p User=llt -p EnvironmentFile="$reader/.env" \
    -p WorkingDirectory="$reader" "$@"
}

as_reader "$reader/scripts/backup.sh" backups/course-import --local-with-env
as_reader "$reader/.venv/bin/python" scripts/import-course-words.py "$stage"

sudo systemctl restart ll-textreader
curl -fsS --retry 10 --retry-delay 1 --retry-all-errors --max-time 5 \
  -o /dev/null http://127.0.0.1:8000/api/health
echo "up"
