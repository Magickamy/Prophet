#!/usr/bin/env bash
set -uo pipefail

OUT="${1:-logs/benchmark-latest.jsonl}"
case "$OUT" in
  */*) LOG="${OUT%/*}/xray-diagnostic.log" ;;
  *) LOG="xray-diagnostic.log" ;;
esac
UUID="${PROPHET_UUID:-}"
HOST="dark.magickamy.ir"
SOCKS="127.0.0.1:10808"
BYTES="${BENCH_BYTES:-1000000}"
ROUNDS="${BENCH_ROUNDS:-1}"
TIMEOUT="${BENCH_TIMEOUT:-18}"
PROBE_TIMEOUT="${BENCH_PROBE_TIMEOUT:-8}"
ERR="/tmp/prophet-curl.err"
mkdir -p "$(dirname "$OUT")"
: > "$OUT"
: > "$LOG"

if [[ -z "$UUID" ]]; then
  jq -cn --arg sha "${GITHUB_SHA:-local}" --arg ts "$(date -u +%FT%TZ)" \
    '{timestamp:$ts,commit:$sha,status:"skipped",reason:"PROPHET_UUID secret missing"}' >> "$OUT"
  echo "PROPHET_UUID secret missing; protocol benchmark skipped."
  exit 0
fi

if ! command -v xray >/dev/null 2>&1; then
  echo "Xray binary missing" | tee -a "$LOG"
  exit 1
fi
if ! command -v jq >/dev/null 2>&1; then
  echo "jq binary missing" | tee -a "$LOG"
  exit 1
fi

dd if=/dev/zero of=/tmp/prophet-upload.bin bs=1M count=2 status=none
dd if=/dev/zero of=/tmp/prophet-probe-upload.bin bs=256K count=1 status=none
cat > /tmp/prophet-xray.json <<JSON
{"log":{"loglevel":"info"},"inbounds":[{"listen":"127.0.0.1","port":10808,"protocol":"socks","settings":{"udp":false}}],"outbounds":[{"protocol":"vless","settings":{"vnext":[{"address":"$HOST","port":443,"users":[{"id":"$UUID","encryption":"none"}]}]},"streamSettings":{"network":"ws","security":"tls","tlsSettings":{"serverName":"$HOST","alpn":["http/1.1"]},"wsSettings":{"path":"/members/=","headers":{"Host":"$HOST"}}}}]}
JSON

xray run -c /tmp/prophet-xray.json >/tmp/prophet-xray.log 2>&1 &
PID=$!
cleanup() {
  kill "$PID" 2>/dev/null || true
  wait "$PID" 2>/dev/null || true
  if [[ -f /tmp/prophet-xray.log ]]; then
    printf '\n=== Xray runtime log (UUID redacted; last 100 lines) ===\n' >> "$LOG"
    sed "s/$UUID/[REDACTED]/g" /tmp/prophet-xray.log | tail -n 100 >> "$LOG"
  fi
}
trap cleanup EXIT

ready=0
for i in $(seq 1 12); do
  if curl -fsS --http1.1 --connect-timeout 2 --max-time 4 \
      --proxy "socks5h://$SOCKS" \
      https://www.cloudflare.com/cdn-cgi/trace -o /dev/null 2>"$ERR"; then
    ready=1
    break
  fi
  sleep 0.5
done
if [[ "$ready" != 1 ]]; then
  echo "Tunnel readiness probe failed." | tee -a "$LOG"
  printf '%s\n' "$(tr '\n' ' ' < "$ERR" | cut -c1-240)" >> "$LOG"
  jq -cn --arg sha "${GITHUB_SHA:-local}" --arg ts "$(date -u +%FT%TZ)" \
    '{timestamp:$ts,commit:$sha,route:"proxy",kind:"startup",status:"error",reason:"VLESS tunnel readiness probe failed"}' >> "$OUT"
  exit 0
fi

record_probe() {
  local route="$1" name="$2" url="$3"
  local args=() result rc code sec bytes detail status
  [[ "$route" == proxy ]] && args=(--proxy "socks5h://$SOCKS")
  result=$(curl -sS --http1.1 --connect-timeout 4 --max-time "$PROBE_TIMEOUT" \
    "${args[@]}" -o /dev/null -w '%{http_code} %{time_total} %{size_download}' \
    "$url" 2>"$ERR")
  rc=$?
  read -r code sec bytes <<< "$result"
  detail=$(tr '\n' ' ' < "$ERR" | cut -c1-240)
  status="error"
  if [[ "$rc" -eq 0 && "$code" =~ ^[23][0-9][0-9]$ ]]; then status="ok"; fi
  jq -cn --arg ts "$(date -u +%FT%TZ)" --arg sha "${GITHUB_SHA:-local}" \
    --arg route "$route" --arg name "$name" --arg status "$status" \
    --arg code "${code:-000}" --arg sec "${sec:-}" --arg bytes "${bytes:-}" \
    --arg rc "$rc" --arg reason "$detail" \
    '{timestamp:$ts,commit:$sha,route:$route,kind:"probe",test:$name,status:$status,
      http_code:(if ($code|test("^[0-9]{3}$")) then ($code|tonumber) else null end),
      seconds:(if $sec=="" then null else ($sec|tonumber) end),
      bytes:(if $bytes=="" then null else ($bytes|tonumber) end),
      curl_exit:($rc|tonumber),reason:(if $reason=="" then null else $reason end)}' | tee -a "$OUT"
}

record_measurement() {
  local route="$1" direction="$2" url="$3" file="$4"
  local args=() result rc code sec bytes detail status target
  [[ "$route" == proxy ]] && args=(--proxy "socks5h://$SOCKS")
  target="${url#https://}"
  target="${target%%/*}"
  if [[ "$direction" == download ]]; then
    result=$(curl -sS --http1.1 --connect-timeout 5 --max-time "$TIMEOUT" \
      "${args[@]}" -o /dev/null -w '%{http_code} %{time_total} %{size_download}' \
      "$url" 2>"$ERR")
  else
    result=$(curl -sS --http1.1 --connect-timeout 5 --max-time "$TIMEOUT" \
      "${args[@]}" -X POST --data-binary "@$file" -o /dev/null \
      -w '%{http_code} %{time_total} %{size_upload}' "$url" 2>"$ERR")
  fi
  rc=$?
  read -r code sec bytes <<< "$result"
  detail=$(tr '\n' ' ' < "$ERR" | cut -c1-240)
  status="error"
  if [[ "$rc" -eq 0 && "$code" =~ ^2[0-9][0-9]$ && "${sec:-0}" != "0" ]]; then status="ok"; fi
  jq -cn --arg ts "$(date -u +%FT%TZ)" --arg sha "${GITHUB_SHA:-local}" \
    --arg route "$route" --arg target "$target" --arg direction "$direction" --arg status "$status" \
    --arg code "${code:-000}" --arg sec "${sec:-}" --arg bytes "${bytes:-}" \
    --arg rc "$rc" --arg reason "$detail" \
    '{timestamp:$ts,commit:$sha,route:$route,kind:"throughput",target:$target,direction:$direction,status:$status,
      http_code:(if ($code|test("^[0-9]{3}$")) then ($code|tonumber) else null end),
      seconds:(if $sec=="" then null else ($sec|tonumber) end),
      bytes:(if $bytes=="" then null else ($bytes|tonumber) end),
      mbps:(if $sec!="" and $bytes!="" and ($sec|tonumber)>0 then ((($bytes|tonumber)*8)/(($sec|tonumber)*1000000)) else null end),
      curl_exit:($rc|tonumber),reason:(if $reason=="" then null else $reason end)}' | tee -a "$OUT"
}

echo "Production control baseline only: dark.magickamy.ir runs the deployed Worker, not this branch candidate." | tee -a "$LOG"
echo "=== Independent destination probes (direct vs VLESS proxy) ===" | tee -a "$LOG"
for item in \
  "cloudflare_trace|https://www.cloudflare.com/cdn-cgi/trace" \
  "google_204|https://www.google.com/generate_204" \
  "speed_small|https://speed.cloudflare.com/__down?bytes=65536"; do
  name="${item%%|*}"
  url="${item#*|}"
  record_probe direct "$name" "$url"
  record_probe proxy "$name" "$url"
done

echo "=== Payload throughput tests ===" | tee -a "$LOG"
for round in $(seq 1 "$ROUNDS"); do
  record_measurement direct download "https://speed.cloudflare.com/__down?bytes=$BYTES" ""
  record_measurement direct upload "https://speed.cloudflare.com/__up" /tmp/prophet-upload.bin
  record_measurement proxy download "https://speed.cloudflare.com/__down?bytes=$BYTES" ""
  record_measurement proxy upload "https://speed.cloudflare.com/__up" /tmp/prophet-upload.bin

  # Cross-check actual payload transfer against an independent origin.
  record_measurement direct download "https://www.google.com/" ""
  record_measurement proxy download "https://www.google.com/" ""
  record_measurement direct download "https://httpbin.org/bytes/262144" ""
  record_measurement proxy download "https://httpbin.org/bytes/262144" ""
  record_measurement direct upload "https://httpbin.org/post" /tmp/prophet-probe-upload.bin
  record_measurement proxy upload "https://httpbin.org/post" /tmp/prophet-probe-upload.bin
done

echo "Diagnostic benchmark completed; probe and transfer failures remain in JSONL." | tee -a "$LOG"
