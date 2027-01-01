#!/bin/bash
# Exercises how start-soloist picks the volume mode, without a real
# config-server, audiocontrol or Soloist. A sed-substituted copy points the
# script's fixed addresses and paths at a loopback HTTP server and at mocks,
# the same style as the other two suites. The mock Soloist records the
# arguments and the environment it was started with.
set -u
FAILURES=0

SCRIPT="$(dirname "$0")/../scripts/start-soloist"
WORKDIR=$(mktemp -d)
SERVER_PID=""
LATE_SERVER_PID=""
trap 'kill $SERVER_PID $LATE_SERVER_PID 2>/dev/null; rm -rf "$WORKDIR"' EXIT

# One server plays both config-server (the API key) and audiocontrol (the
# volume). $WORKDIR/volume.json is the volume answer. It writes its own port
# once it is bound, so there is no fixed port and no fixed sleep.
cat > "$WORKDIR/server.py" <<'EOF'
import http.server, pathlib, sys

workdir = pathlib.Path(sys.argv[1])


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/volume/info":
            body = (workdir / "volume.json").read_bytes()
        else:
            body = b'{"status": "success", "data": {"value": "test-key"}}'
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


port = int(sys.argv[2]) if len(sys.argv) > 2 else 0
server = http.server.HTTPServer(("127.0.0.1", port), Handler)
(workdir / "port.new").write_text(str(server.server_address[1]))
(workdir / "port.new").rename(workdir / "port")
server.serve_forever()
EOF
python3 "$WORKDIR/server.py" "$WORKDIR" &
SERVER_PID=$!
for _ in $(seq 1 100); do
  [ -s "$WORKDIR/port" ] && break
  sleep 0.1
done
SERVER="http://127.0.0.1:$(cat "$WORKDIR/port")"

printf '#!/bin/sh\nexit 0\n' > "$WORKDIR/config-soundcard"
chmod +x "$WORKDIR/config-soundcard"
whoami > "$WORKDIR/hifiberry.user"

# Usage: make_script <audiocontrol address> [retries]. No retries by default:
# they would only make the unreachable case slow.
make_script() {
  sed -e "s|http://127.0.0.1:1081|${SERVER}|" \
      -e "s|http://127.0.0.1:1080|$1|" \
      -e "s|--retry 60|--retry ${2:-0}|" \
      -e "s|/usr/bin/config-soundcard|${WORKDIR}/config-soundcard|" \
      -e "s|/etc/hifiberry.user|${WORKDIR}/hifiberry.user|g" \
      "$SCRIPT" > "$WORKDIR/start-soloist-under-test"
  chmod +x "$WORKDIR/start-soloist-under-test"
}

# Usage: run_case <name> <--help text> <expected mode> <expected volume
# arguments> <expected PIPEWIRE_PROPS>
run_case() {
  local name="$1" help_text="$2" mode="$3" args="$4" props="$5"
  local home="$WORKDIR/home" actual
  rm -rf "$home"
  mkdir -p "$home/.local/bin" "$home/.local/share/soloist"
  # Left over from an earlier start in the other mode; must be replaced.
  echo "stale" > "$home/.local/share/soloist/volume-mode"
  cat > "$home/.local/bin/soloist" <<EOF
#!/bin/bash
if [ "\$1" = "--help" ]; then
  echo "$help_text"
  exit 0
fi
echo "\$*" | grep -oE -- '(--volume-passthrough )?--initial-volume [0-9]+' > "$home/args"
echo "\${PIPEWIRE_PROPS:-none}" > "$home/props"
EOF
  chmod +x "$home/.local/bin/soloist"

  HOME="$home" "$WORKDIR/start-soloist-under-test" > "$home/output" 2>&1
  actual="$(cat "$home/.local/share/soloist/volume-mode" "$home/args" "$home/props" 2>&1)"
  if [ "$actual" = "$(printf '%s\n%s\n%s' "$mode" "$args" "$props")" ]; then
    echo "ok   - $name"
  else
    echo "FAIL - $name (got the following; output of start-soloist after it)"
    printf '%s\n' "$actual" | sed 's/^/       /'
    sed 's/^/       /' "$home/output"
    FAILURES=$((FAILURES + 1))
  fi
}

NEW_HELP="-i, --initial-volume <n> Initial volume
      --volume-passthrough  Report volume changes"
OLD_HELP="-i, --initial-volume <n> Initial volume"
NO_RESTORE='{ state.restore-props = false }'

unset PIPEWIRE_PROPS
make_script "$SERVER"

echo '{"available": true, "current_state": {"percentage": 26.4}}' > "$WORKDIR/volume.json"
run_case "passthrough starts at the device volume" \
  "$NEW_HELP" passthrough "--volume-passthrough --initial-volume 26" "$NO_RESTORE"

echo '{"available": true, "current_state": {"percentage": 0.0}}' > "$WORKDIR/volume.json"
run_case "a muted device is a valid volume" \
  "$NEW_HELP" passthrough "--volume-passthrough --initial-volume 0" "$NO_RESTORE"

run_case "a build without the flag attenuates in software" \
  "$OLD_HELP" software "--initial-volume 100" none

echo '{"available": false, "control_info": null, "current_state": null}' > "$WORKDIR/volume.json"
run_case "a card without volume control attenuates in software" \
  "$NEW_HELP" software "--initial-volume 100" none

# At boot audiocontrol can open its port after this script has started. The
# second server takes a port, releases it, and comes back on it 2s later.
echo '{"available": true, "current_state": {"percentage": 26.4}}' > "$WORKDIR/volume.json"
LATE_PORT=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
make_script "http://127.0.0.1:${LATE_PORT}" 60
(sleep 2; exec python3 "$WORKDIR/server.py" "$WORKDIR" "$LATE_PORT") &
LATE_SERVER_PID=$!
run_case "waits for an audiocontrol that starts late" \
  "$NEW_HELP" passthrough "--volume-passthrough --initial-volume 26" "$NO_RESTORE"

make_script "http://127.0.0.1:1"
run_case "audiocontrol not reachable attenuates in software" \
  "$NEW_HELP" software "--initial-volume 100" none

exit $FAILURES
