#!/usr/bin/env bash
# ==============================================================================
# Auxiliary Script: Inspect Production CouchDB Tasks via Pure Docker Commands
# ==============================================================================

echo "=== 1. Listing running Docker containers ==="
docker ps

echo ""
echo "=== 2. Finding API container name/ID ==="
API_CONTAINER=$(docker ps --format "{{.Names}}" | grep -i "api" | head -n 1)
if [ -z "$API_CONTAINER" ]; then
    API_CONTAINER=$(docker ps --format "{{.ID}}" | head -n 1)
fi
echo "Found API container: $API_CONTAINER"

echo ""
echo "=== 3. Scanning for duplicate tasks grouped by (info_hash, task_type) via API container using app CouchDBClient ==="
echo "ZnJvbSB0b3JyZW50X3N0YXRzLmRiLmNsaWVudCBpbXBvcnQgQ291Y2hEQkNsaWVudApmcm9tIHRvcnJlbnRfc3RhdHMuc2V0dGluZ3MgaW1wb3J0IGNvdWNoZGJfc2V0dGluZ3MKY2xpZW50ID0gQ291Y2hEQkNsaWVudChkYl9uYW1lPWNvdWNoZGJfc2V0dGluZ3MuY291Y2hkYl90YXNrc19kYl9uYW1lKQpkYiA9IGNsaWVudC5nZXRfZGIoKQpjb3VudHMgPSB7fQpmb3IgZG9jX2lkIGluIGRiOgogICAgaWYgZG9jX2lkLnN0YXJ0c3dpdGgoIl8iKTogY29udGludWUKICAgIGRvYyA9IGRiLmdldChkb2NfaWQpCiAgICBpZiBub3QgZG9jOiBjb250aW51ZQogICAgaWggPSBkb2MuZ2V0KCJpbmZvX2hhc2giKQogICAgdHQgPSBkb2MuZ2V0KCJ0YXNrX3R5cGUiKQogICAgc3QgPSBkb2MuZ2V0KCJzdGF0dXMiKQogICAga2V5ID0gKGloLCB0dCkKICAgIGNvdW50cy5zZXRkZWZhdWx0KGtleSwgW10pLmFwcGVuZCh7ImlkIjogZG9jLmdldCgiX2lkIiksICJzdGF0dXMiOiBzdCwgImNyZWF0ZWRfYXQiOiBkb2MuZ2V0KCJjcmVhdGVkX2F0Iil9KQoKZm91bmRfZHVwZXMgPSBGYWxzZQpmb3IgaywgdiBpbiBjb3VudHMuaXRlbXMoKToKICAgIGlmIGxlbih2KSA+IDE6CiAgICAgICAgZm91bmRfZHVwZXMgPSBUcnVlCiAgICAgICAgcHJpbnQoZiJEVVBMSUNBVEUgRk9VTkQgLT4gSW5mb0hhc2g6IHtrWzBdfSB8IFR5cGU6IHtrWzFdfSB8IENvdW50OiB7bGVuKHYpfSIpCiAgICAgICAgZm9yIHQgaW4gdjoKICAgICAgICAgICAgcHJpbnQoZiIgIC0gVGFzayBJRDoge3RbJ2lkJ119IHwgU3RhdHVzOiB7dFsnc3RhdHVzJ119IikKaWYgbm90IGZvdW5kX2R1cGVzOgogICAgcHJpbnQoIk5vIGR1cGxpY2F0ZSB0YXNrcyBmb3VuZCBhY3Jvc3MgKGluZm9faGFzaCwgdGFza190eXBlKS4iKQo=" | base64 -d | docker exec -i "$API_CONTAINER" python3

echo ""
echo "=== Done ==="
