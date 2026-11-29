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
echo "=== 3. Scanning for duplicate tasks grouped by (info_hash, task_type) via API container ==="
echo "aW1wb3J0IHVybGxpYi5yZXF1ZXN0LCBqc29uLCBvcwpjb3VjaF91cmwgPSBvcy5lbnZpcm9uLmdldCgiQ09VQ0hEQl9VUkwiLCAiaHR0cDovL2FkbWluOmFkbWluQGNvdWNoZGI6NTk4NCIpCnRhc2tzX3VybCA9IGYie2NvdWNoX3VybH0vdG9ycmVudF9zdGF0c190YXNrcy9fYWxsX2RvY3M/aW5jbHVkZV9kb2NzPXRydWUiCnRyeToKICAgIHJlcSA9IHVybGxpYi5yZXF1ZXN0LnVybG9wZW4odGFza3NfdXJsKQogICAgZGF0YSA9IGpzb24ubG9hZHMocmVxLnJlYWQoKS5kZWNvZGUoKSkKICAgIGNvdW50cyA9IHt9CiAgICBmb3Igcm93IGluIGRhdGEuZ2V0KCJyb3dzIiwgW10pOgogICAgICAgIGRvYyA9IHJvdy5nZXQoImRvYyIsIHt9KQogICAgICAgIGlmIGRvYy5nZXQoIl9pZCIsICIiKS5zdGFydHN3aXRoKCJfIik6IGNvbnRpbnVlCiAgICAgICAgaWggPSBkb2MuZ2V0KCJpbmZvX2hhc2giKQogICAgICAgIHR0ID0gZG9jLmdldCgidGFza190eXBlIikKICAgICAgICBzdCA9IGRvYy5nZXQoInN0YXR1cyIpCiAgICAgICAga2V5ID0gKGloLCB0dCkKICAgICAgICBjb3VudHMuc2V0ZGVmYXVsdChrZXksIFtdKS5hcHBlbmQoeyJpZCI6IGRvYy5nZXQoIl9pZCIpLCAic3RhdHVzIjogc3QsICJjcmVhdGVkX2F0IjogZG9jLmdldCgiY3JlYXRlZF9hdCIpfSkKICAgIAogICAgZm91bmRfZHVwZXMgPSBGYWxzZQogICAgZm9yIGssIHYgaW4gY291bnRzLml0ZW1zKCk6CiAgICAgICAgaWYgbGVuKHYpID4gMToKICAgICAgICAgICAgZm91bmRfZHVwZXMgPSBUcnVlCiAgICAgICAgICAgIHByaW50KGYiRFVQTElDQVRFIEZPVU5EIC0+IEluZm9IYXNoOiB7a1swXX0gfCBUeXBlOiB7a1sxXX0gfCBDb3VudDoge2xlbih2KX0iKQogICAgICAgICAgICBmb3IgdCBpbiB2OgogICAgICAgICAgICAgICAgcHJpbnQoZiIgIC0gVGFzayBJRDoge3RbJ2lkJ119IHwgU3RhdHVzOiB7dFsnc3RhdHVzJ119IHwgQ3JlYXRlZEF0OiB7dFsnY3JlYXRlZF9hdCddfSIpCiAgICBpZiBub3QgZm91bmRfZHVwZXM6CiAgICAgICAgcHJpbnQoIk5vIGR1cGxpY2F0ZSB0YXNrcyBmb3VuZCBhY3Jvc3MgKGluZm9faGFzaCwgdGFza190eXBlKS4iKQpleGNlcHQgRXhjZXB0aW9uIGFzIGU6CiAgICBwcmludChmIkVycm9yIHNjYW5uaW5nIHRhc2tzOiB7ZX0iKQo=" | base64 -d | docker exec -i "$API_CONTAINER" python3

echo ""
echo "=== Done ==="
