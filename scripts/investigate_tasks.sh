#!/usr/bin/env bash
# ==============================================================================
# Auxiliary Script: Inspect Production CouchDB Tasks via Pure Docker Commands
# ==============================================================================

echo "=== 1. Listing running Docker containers ==="
docker ps

echo ""
echo "=== 2. Finding CouchDB container ID/name ==="
CONTAINER_ID=$(docker ps --filter "ancestor=couchdb" --format "{{.ID}}" | head -n 1)
if [ -z "$CONTAINER_ID" ]; then
    CONTAINER_ID=$(docker ps --format "{{.Names}}" | grep -i "couchdb" | head -n 1)
fi

if [ -z "$CONTAINER_ID" ]; then
    echo "ERROR: Could not find running CouchDB container automatically."
    echo "Please set COUCHDB_CONTAINER manually or check 'docker ps'."
    exit 1
fi

echo "Found CouchDB container: $CONTAINER_ID"

echo ""
echo "=== 3. Listing all tasks in 'torrent_stats_tasks' database ==="
docker exec -it "$CONTAINER_ID" curl -s http://localhost:5984/torrent_stats_tasks/_all_docs?include_docs=true

echo ""
echo "=== 4. Querying tasks for a specific info_hash (Mango query) ==="
# Usage: ./scripts/investigate_tasks.sh <info_hash>
INFO_HASH="${1:-0d323a3e19362269f3c759400a224ba94b68de8c}"
echo "Querying tasks for info_hash: $INFO_HASH"

docker exec -it "$CONTAINER_ID" curl -s -X POST http://localhost:5984/torrent_stats_tasks/_find \
  -H "Content-Type: application/json" \
  -d "{\"selector\": {\"info_hash\": \"$INFO_HASH\"}}"

echo ""
echo "=== Done ==="
