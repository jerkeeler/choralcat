#!/usr/bin/env bash
# Usage: ./deploy.sh <short git sha>, runs on the server and needs the image for that commit on ghcr.io
set -euo pipefail
cd /apps/choralcat

export VERSION=${1:?Pass the short git sha to deploy}

echo "Checking out commit ${VERSION}..."
git fetch
git checkout "$VERSION"

# Pull before stopping anything so a missing image cannot take the site down
echo "Pulling image for version ${VERSION}..."
docker pull "ghcr.io/jerkeeler/choralcat:${VERSION}"

echo "Stopping services on version $(cat .version 2>/dev/null || echo unknown)"
make dock_down

if [ -f data/db.sqlite3 ]; then
    # The backup cleanup task only matches *.sqlite3, so it leaves this file alone
    cp data/db.sqlite3 data/backups/pre_deploy.bak
fi

echo "Migrating the database..."
make dock_migrate

echo "Starting up services on version ${VERSION}"
make dock_up
echo "${VERSION}" > .version

echo "Deploy complete!"
