#!/usr/bin/env bash
set -uo pipefail
OUT="${1:-logs/benchmark-latest.jsonl}"
UUID="${PROPHET_UUID:-}"
HOST="dark.magickamy.ir"
SOCKS="127.0.0.1:10808"
BYTES="${BENCH_BYTES:-1000000}"
ROUNDS="${BENCH_ROUNDS:-2}"
TIMEOUT="${BENCH_TIMEOUT:-25}"
mkdir -p "$(dirname "$OUT")"
: > "$OUT"
if [[ -z "$UUID" ]]; then
  printf '{"status":"skipped","reason":"PROPHET_UUID secret missing","commit":"%s","timestamp":"%s"}\n' "${GITHUB_SHA:-local}" "$(date -u +%FT%TZ)" >> "$OUT"
  echo "PROPHET_UUID secret missing; protocol benchmark skipped."
  exit 0
fi
command -v xray >/dev/null || { echo "Xray binary missing"; exit 1; }
dd if=/dev/zero of=/tmp/prophet-upload.bin bs=1M count=2 status=none
cat > /tmp/prophet-xray.json <<JSON
{"log":{"loglevel":"warning"},"inbounds":[{"listen":"127.0.0.1","port":10808,"protocol":"socks","settings":{"udp":false}}],"outbounds":[{"protocol":"vless","settings":{"vnext":[{"address":"$HOST","port":443,"users":[{"id":"$UUID","encryption":"none"}]}]},"streamSettings":{"network":"ws","security":"tls","tlsSettings":{"serverName":"$HOST","alpn":["http/1.1"]},"wsSettings":{"path":"/members/=","headers":{"Host":"$HOST"}}}}]}
JSON
xray run -c /tmp/prophet-xray.json >/tmp/prophet-xray.log 2>&1 &
PID=$!
trap 'kill "$PID" 2>/dev/null || true' EXIT
ready=0
for i in $(seq 1 20); do
  if curl -fsS --connect-timeout 3 --max-time 5 --proxy "socks5h://$SOCKS" https://www.cloudflare.com/cdn-cgi/trace >/dev/null 2>&1; then ready=1; break; fi
  sleep 1
done
if [[ "$ready" != 1 ]]; then
  tail -n 30 /tmp/prophet-xray.log || true
  printf '{"status":"error","reason":"VLESS tunnel startup failed","commit":"%s","timestamp":"%s"}\n' "${GITHUB_SHA:-local}" "$(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi
measure(){
  local route="$1" direction="$2" url="$3" file="$4"
  local args=()
  [[ "$route" == proxy ]] && args=(--proxy "socks5h://$SOCKS")
  local result rc sec bytes
  if [[ "$direction" == download ]]; then
    result=$(curl -fsS --connect-timeout 8 --max-time "$TIMEOUT" --retry 1 --retry-all-errors --retry-delay 1 "${args[@]}" -o /dev/null -w '%{time_total} %{size_download}' "$url" 2>/tmp/prophet-curl.err)
    rc=$?
  else
    result=$(curl -fsS --connect-timeout 8 --max-time "$TIMEOUT" --retry 1 --retry-all-errors --retry-delay 1 "${args[@]}" -X POST --data-binary "@$file" -o /dev/null -w '%{time_total} %{size_upload}' "$url" 2>/tmp/prophet-curl.err)
    rc=$?
  fi
  if [[ "$rc" -eq 0 ]]; then
    read -r sec bytes <<< "$result"
    awk -v route="$route" -v dir="$direction" -v sec="$sec" -v bytes="$bytes" -v sha="${GITHUB_SHA:-local}" -v ts="$(date -u +%FT%TZ)" 'BEGIN { printf("{\"timestamp\":\"%s\",\"commit\":\"%s\",\"route\":\"%s\",\"direction\":\"%s\",\"status\":\"ok\",\"seconds\":%.4f,\"bytes\":%.0f,\"mbps\":%.3f}\n",ts,sha,route,dir,sec,bytes,(bytes*8)/(sec*1000000)); }' | tee -a "$OUT"
  else
    local detail
    detail=$(tr '\n' ' ' </tmp/prophet-curl.err | cut -c1-240)
    printf '{"timestamp":"%s","commit":"%s","route":"%s","direction":"%s","status":"error","curl_exit":%s,"reason":"%s"}\n' "$(date -u +%FT%TZ)" "${GITHUB_SHA:-local}" "$route" "$direction" "$rc" "$detail" | tee -a "$OUT"
  fi
}
for round in $(seq 1 "$ROUNDS"); do
  measure direct download "https://speed.cloudflare.com/__down?bytes=$BYTES" ""
  measure direct upload "https://speed.cloudflare.com/__up" /tmp/prophet-upload.bin
  measure proxy download "https://speed.cloudflare.com/__down?bytes=$BYTES" ""
  measure proxy upload "https://speed.cloudflare.com/__up" /tmp/prophet-upload.bin
done
echo "Benchmark completed; failed measurements are recorded without aborting log persistence."
