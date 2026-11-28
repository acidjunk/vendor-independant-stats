#!/bin/sh
# Builds the three images with host networking. Use this when `docker compose build`
# cannot reach package mirrors from the default bridge network (seen on this host).
set -e
cd "$(dirname "$0")"
docker build --network host -t wireless-stats/thingsdb:1.11.1 thingsdb
docker build --network host -t wireless-stats/backend:dev backend
docker build --network host -t wireless-stats/frontend:dev frontend
