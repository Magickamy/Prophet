#!/usr/bin/env bash
set -euo pipefail
OUT="${1:-logs/benchmark-latest.jsonl}"
UUID="${PROPHET_UUID:-}"
HOST="dark.magickamy.ir"
SOCKS="127.0.0.1:10808"
BYTES="${BENCH_BYTES:-3000000}"
ROUNDS="${BENCH_ROUNDS:-2}"
mkdir -p "$(dirname "$OUT")"
: > "$OUT"
if [[ -z "$UUID" ]]; then
  printf '{"status":"skipped","reason":"PROPHET_UUID secret missing","commit":"%s","timestamp":"%s"}\n' "${GITHUB_SHA:-local}" "$(date -u +%FT%TZ)" >> "$OUT"
  echo "Set repository Actions secret PROPHET_UUID once to enable real VLESS tests."
  exit 0
fi
command -v xray >/dev/null
dd if=/dev/zero of=/tmp/prophet-upload.bin bs=1M count=4 status=none
cat > /tmp/prophet-xray.json <<JSON
{"log":{"loglevel":"warning"},"inbounds":[{"listen":"127.0.0.1","port":10808,"protocol":"socks","settings":{"udp":false}}],"outbounds":[{"protocol":"vless","settings":{"vnext":[{"address":"$HOST","port":443,"users":[{"id":"$UUID","encryption":"none"}]}]},"streamSettings":{"network":"ws","security":"tls","tlsSettings":{"serverName":"$HOST","alpn":["http/1.1"]},"wsSettings":{"path":"/members/=","headers":{"Host":"$HOST"}}}}]}
JSON
xray run -c /tmp/prophet-xray.json >/tmp/prophet-xray.log 2>&1 &
PID=$!
trap 'kill "$PID" 2>/dev/null || true' EXIT
ready=0
for i in $(seq 1 25); do
 if curl -fsS --max-time 3 --proxy "socks5h://$SOCKS" https://www.cloudflare.com/cdn-cgi/trace >/dev/null 2>&1; then ready=1; break; fi
 sleep 1
done
if [[ "$ready" != 1 ]]; then cat /tmp/prophet-xray.log; echo "VLESS tunnel startup failed"; exit 1; fi
measure(){
 local route="$1" direction="$2" url="$3" file="$4"
 local args=()
 [[ "$route" == proxy ]] && args=(--proxy "socks5h://$SOCKS")
 local result
 if [[ "$direction" == download ]]; then
  result=$(curl -fsS --max-time 65 "${args[@]}" -o /dev/null -w '%{time_total} %{size_download}' "$url")
 else
  result=$(curl -fsS --max-time 65 "${args[@]}" -X POST --data-binary "@$file" -o /dev/null -w '%{time_total} %{size_upload}' "$url")
 fi
 read -r sec bytes <<< "$result"
 awk -v route="$route" -v dir="$direction" -v sec="$sec" -v bytes="$bytes" -v sha="${GITHUB_SHA:-local}" -v ts="$(date -u +%FT%TZ)" 'BEGIN { printf("{\"timestamp\":\"%s\",\"commit\":\"%s\",\"route\":\"%s\",\"direction\":\"%s\",\"seconds\":%.4f,\"bytes\":%.0f,\"mbps\":%.3f}\n",ts,sha,route,dir,sec,bytes,(bytes*8)/(sec*1000000)); }' | tee -a "$OUT"
}
for round in $(seq 1 "$ROUNDS"); do
 measure direct download "https://speed.cloudflare.com/__down?bytes=$BYTES" ""
 measure direct upload "https://speed.cloudflare.com/__up" /tmp/prophet-upload.bin
 measure proxy download "https://speed.cloudflare.com/__down?bytes=$BYTES" ""
 measure proxy upload "https://speed.cloudflare.com/__up" /tmp/prophet-upload.bin
done
