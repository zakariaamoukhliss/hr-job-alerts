#!/bin/sh
# THROWAWAY entrypoint for the one-shot Railway probe service. Not production code.
# PROBES is a space-separated list of: rekrute linkedin indeed. Default: NOTHING. The probes are finished (Rekrute
# returned 403, LinkedIn 429), and a service that tracks `main` redeploys on every push, so a default probe would hit
# the sites again on each push. Set PROBES explicitly to run one.
PROBES="${PROBES:-}"
mkdir -p /tmp/out
for p in $PROBES; do
  case "$p" in
    rekrute)  # REKRUTE_FILTERS, e.g. "positionId=12 sectorId=34", skips discovery on a second pass
              set -- ; for f in $REKRUTE_FILTERS; do set -- "$@" --filter "$f"; done
              python spike/probe_rekrute.py --out /tmp/out/rekrute.json "$@" ;;
    linkedin) python spike/run_spike.py --source linkedin --out /tmp/out ;;
    indeed)   python spike/run_spike.py --source indeed --out /tmp/out ;;
    *)        echo "unknown probe: $p" ;;
  esac
done
echo "==== DONE: results are served on port ${PORT:-8080} for one hour ===="
cd /tmp/out || exit 0
# Allowlisted job rows only (no descriptions, no personal data). Stops after an hour; exit 0 so nothing restarts it.
timeout 3600 python -m http.server "${PORT:-8080}" --bind 0.0.0.0
exit 0
