#!/usr/bin/env bash
# lab start m21 - catch-up: nothing to restore. M21 builds its own small cluster 'upg' next to 'lab'
# and deletes it in the clean-up; this only checks that the main cluster is there.
source "$(dirname "$0")/../lib/catchup.sh"
cu_context
cu_done
