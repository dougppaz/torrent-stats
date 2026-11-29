#!/usr/bin/env bash
# ==============================================================================
# Auxiliary Script: Inspect Production CouchDB Tasks via Pure Docker Commands
# ==============================================================================

echo "=== 1. Listing running Docker containers ==="
docker ps

echo ""
echo "=== 2. Finding API and CouchDB container names/IDs ==="
API_CONTAINER=$(docker ps --format "{{.Names}}" | grep -i "api" | head -n 1)
COUCHDB_CONTAINER=$(docker ps --format "{{.Names}}" | grep -i "couchdb" | head -n 1)

echo "Found API container: $API_CONTAINER"
echo "Found CouchDB container: $COUCHDB_CONTAINER"

if [ -z "$API_CONTAINER" ]; then
    API_CONTAINER=$(docker ps --format "{{.ID}}" | head -n 1)
fi

echo ""
echo "=== 3. Scanning for duplicate tasks grouped by (info_hash, task_type) via API container ==="
docker exec -it "$API_CONTAINER" python3 -c '
import urllib.request, json, os
couch_url = os.environ.get("COUCHDB_URL", "http://admin:admin@couchdb:5984")
tasks_url = f"{couch_url}/torrent_stats_tasks/_all_docs?include_docs=true"
try:
    req = urllib.request.urlopen(tasks_url)
    data = json.loads(req.read().decode())
    counts = {}
    for row in data.get("rows", []):
        doc = row.get("doc", {})
        if doc.get("_id", "").startswith("_"): continue
        ih = doc.get("info_hash")
        tt = doc.get("task_type")
        st = doc.get("status")
        key = (ih, tt)
        counts.setdefault(key, []).append({"id": doc.get("_id"), "status": st, "created_at": doc.get("created_at")})
    
    found_dupes = False
    for k, v in counts.items():
        if len(v) > 1:
            found_dupes = True
            print(f"DUPLICATE FOUND -> InfoHash: {k[0]} | Type: {k[1]} | Count: {len(v)}")
            for t in v:
                print(f"  - Task ID: {t[\"id\"]} | Status: {t[\"status\"]} | CreatedAt: {t[\"created_at\"]}")
    if not found_dupes:
        print("No duplicate tasks found across (info_hash, task_type).")
except Exception as e:
    print(f"Error scanning tasks: {e}")
'

echo ""
echo "=== Done ==="
