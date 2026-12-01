#!/bin/bash
# Create or update the frigate catalogue app with secrets substituted on the NAS.
#
# Runs as root (via the temp-cron channel, see nas/frigate/notes.md). Reads the
# committed config with __FROM_PM__<pm-label> placeholders from $STAGE/app.json
# and the values from VALUES (lines `<pm-label>=<value>`, truenas_admin 0600). Secret values
# never reach stdout: the log in $STAGE/apply.out is redacted.
#
# Also installs the staged Frigate config.yml (and any staged model .onnx) into the
# root-owned config dataset before create/update. Mode `config` installs those
# files and redeploys the app without touching its values.
#
# Usage: bash apply.sh create|update|config
set -uo pipefail
MODE="${1:?usage: apply.sh create|update|config}"
VALUES=/home/truenas_admin/.deploy/frigate-secrets/values.conf
STAGE="$(cd "$(dirname "$0")" && pwd)"
CFG=$STAGE/app.json
OUT=$STAGE/apply.out
exec > "$OUT" 2>&1
# truenas_admin owns $STAGE (700) and reads the redacted log back
trap 'rm -f "$CFG"; chown truenas_admin: "$OUT"' EXIT

CONF_DIR=/mnt/fast/databases/frigate
install -d -m 755 "$CONF_DIR/model_cache"
[ -f "$STAGE/config.yml" ] && install -m 644 "$STAGE/config.yml" "$CONF_DIR/config.yml" && echo "installed config.yml"
for m in "$STAGE"/*.onnx; do
    [ -f "$m" ] && install -m 644 "$m" "$CONF_DIR/model_cache/" && echo "installed model $(basename "$m")" && rm -f "$m"
done
if [ "$MODE" = config ]; then
    midclt call -j app.redeploy frigate >/dev/null && echo "apply.sh config: redeployed" || echo "apply.sh config: redeploy FAILED"
    exit 0
fi

python3 - "$MODE" "$VALUES" "$CFG" <<'PY'
import json, re, subprocess, sys
mode, values_path, cfg_path = sys.argv[1:4]
vals = {}
for line in open(values_path):
    line = line.rstrip("\n")
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        vals[k.strip()] = v
text = open(cfg_path).read()
for k, v in vals.items():
    # values are inserted inside JSON strings and RTSP URLs, so keep them URL- and JSON-safe
    if not re.fullmatch(r"[A-Za-z0-9_.~-]+", v):
        sys.exit(f"value for {k} has characters other than [A-Za-z0-9_.~-]; regenerate with openssl rand -hex")
    text = text.replace("__FROM_PM__" + k, v)
left = sorted(set(re.findall(r"__FROM_PM__[A-Za-z0-9/_.-]+", text)))
if left:
    sys.exit("missing values for: " + ", ".join(left))
cfg = json.loads(text)
if mode == "create":
    args = ["midclt", "call", "-j", "app.create", json.dumps(cfg)]
elif mode == "update":
    args = ["midclt", "call", "-j", "app.update", cfg["app_name"], json.dumps({"values": cfg["values"]})]
else:
    sys.exit("mode must be create or update")
r = subprocess.run(args, capture_output=True, text=True)
log = r.stdout[-3000:] + r.stderr[-3000:]
for v in vals.values():
    if v:
        log = log.replace(v, "<redacted>")
print(log)
print(f"apply.sh {mode}: exit {r.returncode}")
sys.exit(r.returncode)
PY
