#!/usr/bin/env bash
set -uo pipefail

OUT="${1:-logs/benchmark-latest.jsonl}"
SUMMARY="${OUT%.jsonl}-summary.json"
LOG="${OUT%/*}/xray-diagnostic.log"
UUID="${PROPHET_UUID:-}"
HOST="${BENCH_HOST:-dark.magickamy.ir}"
SOCKS="${BENCH_SOCKS:-127.0.0.1:10808}"
ROUNDS="${BENCH_ROUNDS:-2}"
TIMEOUT="${BENCH_TIMEOUT:-12}"
PROBE_TIMEOUT="${BENCH_PROBE_TIMEOUT:-6}"
PAYLOADS="${BENCH_PAYLOADS:-4M,8M}"
ERR="$(mktemp)"
mkdir -p "$(dirname "$OUT")"
: > "$OUT"; : > "$LOG"
cleanup_tmp() { rm -f "$ERR" /tmp/prophet-bench-upload-*.bin; }
trap cleanup_tmp EXIT

if ! command -v jq >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
  echo "jq and python3 are required" >&2; exit 1
fi
if ! [[ "$ROUNDS" =~ ^[1-9][0-9]*$ ]] || (( ROUNDS > 10 )); then
  echo "BENCH_ROUNDS must be between 1 and 10" >&2; exit 1
fi
IFS=',' read -r -a SIZE_LIST <<< "$PAYLOADS"
if (( ${#SIZE_LIST[@]} < 1 || ${#SIZE_LIST[@]} > 4 )); then
  echo "BENCH_PAYLOADS must contain 1-4 sizes (e.g. 4M,8M)" >&2; exit 1
fi
for size in "${SIZE_LIST[@]}"; do
  [[ "$size" =~ ^[1-9][0-9]*[KMG]$ ]] || { echo "Invalid payload size: $size" >&2; exit 1; }
done

jq -cn \
  --arg ts "$(date -u +%FT%TZ)" --arg sha "${GITHUB_SHA:-local}" \
  --arg run "${GITHUB_RUN_ID:-local}" --arg host "$HOST" \
  --arg deployed "${WORKER_DEPLOYED_SHA:-not-exposed-by-worker}" \
  --argjson rounds "$ROUNDS" --arg sizes "$PAYLOADS" \
  '{type:"metadata",timestamp:$ts,candidate_commit:$sha,github_run:$run,host:$host,
    deployed_worker_revision:$deployed,rounds:$rounds,payloads:$sizes,
    transport:"VLESS-WebSocket-TLS",note:"candidate_commit identifies benchmark code, not deployed Worker revision"}' >> "$OUT"

if [[ -z "$UUID" ]]; then
  jq -cn --arg ts "$(date -u +%FT%TZ)" '{type:"status",timestamp:$ts,status:"skipped",reason:"PROPHET_UUID secret missing"}' >> "$OUT"
  echo "PROPHET_UUID missing; production tunnel benchmark skipped."
  exit 0
fi
if ! command -v xray >/dev/null 2>&1; then echo "Xray binary missing" | tee -a "$LOG"; exit 1; fi

cat > /tmp/prophet-xray.json <<JSON
{"log":{"loglevel":"warning"},"inbounds":[{"listen":"127.0.0.1","port":10808,"protocol":"socks","settings":{"udp":false}}],"outbounds":[{"protocol":"vless","settings":{"vnext":[{"address":"$HOST","port":443,"users":[{"id":"$UUID","encryption":"none"}]}]},"streamSettings":{"network":"ws","security":"tls","tlsSettings":{"serverName":"$HOST","alpn":["http/1.1"]},"wsSettings":{"path":"/members/=","headers":{"Host":"$HOST"}}}}]}
JSON
xray run -c /tmp/prophet-xray.json >/tmp/prophet-xray.log 2>&1 &
PID=$!
cleanup_xray() {
  kill "$PID" 2>/dev/null || true; wait "$PID" 2>/dev/null || true
  if [[ -f /tmp/prophet-xray.log ]]; then
    sed "s/$UUID/[REDACTED]/g" /tmp/prophet-xray.log | tail -n 80 >> "$LOG"
  fi
}
trap 'cleanup_xray; cleanup_tmp' EXIT

ready=0
for _ in $(seq 1 12); do
  if curl -fsS --http1.1 --connect-timeout 2 --max-time 4 --proxy "socks5h://$SOCKS" \
      "https://$HOST/cdn-cgi/trace" -o /dev/null 2>"$ERR"; then ready=1; break; fi
  sleep 0.5
done
if [[ "$ready" != 1 ]]; then
  jq -cn --arg ts "$(date -u +%FT%TZ)" '{type:"status",timestamp:$ts,status:"unavailable",reason:"VLESS readiness probe failed"}' >> "$OUT"
  echo "Tunnel readiness failed; details retained in artifact."
  exit 0
fi

record_probe() {
  local route="$1" name="$2" url="$3" args=() result rc code total connect tls first bytes
  [[ "$route" == proxy ]] && args=(--proxy "socks5h://$SOCKS")
  result=$(curl -sS --http1.1 --connect-timeout 4 --max-time "$PROBE_TIMEOUT" "${args[@]}" \
    -o /dev/null -w $'%{http_code}\t%{time_total}\t%{time_connect}\t%{time_appconnect}\t%{time_starttransfer}\t%{size_download}' \
    "$url" 2>"$ERR")
  rc=$?; IFS=$'\t' read -r code total connect tls first bytes <<< "$result"
  jq -cn --arg ts "$(date -u +%FT%TZ)" --arg route "$route" --arg name "$name" \
    --arg code "${code:-000}" --arg total "${total:-}" --arg connect "${connect:-}" \
    --arg tls "${tls:-}" --arg first "${first:-}" --arg rc "$rc" \
    '{type:"probe",timestamp:$ts,route:$route,test:$name,status:(if ($rc=="0" and ($code|test("^[23][0-9][0-9]$")) ) then "ok" else "error" end),
      http_code:(try ($code|tonumber) catch null),total_s:(try ($total|tonumber) catch null),
      connect_s:(try ($connect|tonumber) catch null),tls_s:(try ($tls|tonumber) catch null),
      ttfb_s:(try ($first|tonumber) catch null),curl_exit:($rc|tonumber)}' >> "$OUT"
}

record_transfer() {
  local route="$1" direction="$2" size="$3" bytes="$4" file="$5"
  local args=() result rc code total connect tls first downloaded uploaded target status
  [[ "$route" == proxy ]] && args=(--proxy "socks5h://$SOCKS")
  if [[ "$direction" == download ]]; then
    result=$(curl -sS --http1.1 --connect-timeout 4 --max-time "$TIMEOUT" "${args[@]}" \
      -o /dev/null -w $'%{http_code}\t%{time_total}\t%{time_connect}\t%{time_appconnect}\t%{time_starttransfer}\t%{size_download}\t%{size_upload}' \
      "https://speed.cloudflare.com/__down?bytes=$bytes" 2>"$ERR")
  else
    result=$(curl -sS --http1.1 --connect-timeout 4 --max-time "$TIMEOUT" "${args[@]}" \
      -X POST --data-binary "@$file" -o /dev/null \
      -w $'%{http_code}\t%{time_total}\t%{time_connect}\t%{time_appconnect}\t%{time_starttransfer}\t%{size_download}\t%{size_upload}' \
      "https://speed.cloudflare.com/__up" 2>"$ERR")
  fi
  rc=$?; IFS=$'\t' read -r code total connect tls first downloaded uploaded <<< "$result"
  status="error"; [[ "$rc" -eq 0 && "${code:-}" =~ ^2[0-9][0-9]$ ]] && status="ok"
  jq -cn --arg ts "$(date -u +%FT%TZ)" --arg sha "${GITHUB_SHA:-local}" \
    --arg route "$route" --arg direction "$direction" --arg size "$size" \
    --arg code "${code:-000}" --arg total "${total:-}" --arg connect "${connect:-}" \
    --arg tls "${tls:-}" --arg first "${first:-}" --arg downloaded "${downloaded:-}" \
    --arg uploaded "${uploaded:-}" --arg status "$status" --arg rc "$rc" \
    '{type:"transfer",timestamp:$ts,candidate_commit:$sha,route:$route,direction:$direction,payload:$size,
      status:$status,http_code:(try ($code|tonumber) catch null),
      total_s:(try ($total|tonumber) catch null),connect_s:(try ($connect|tonumber) catch null),
      tls_s:(try ($tls|tonumber) catch null),ttfb_s:(try ($first|tonumber) catch null),
      downloaded_bytes:(try ($downloaded|tonumber) catch null),uploaded_bytes:(try ($uploaded|tonumber) catch null),
      mbps:(if $status=="ok" and ($total|tonumber)>0 then
        (((if $direction=="upload" then ($uploaded|tonumber) else ($downloaded|tonumber) end)*8)/(($total|tonumber)*1000000))
        else null end),curl_exit:($rc|tonumber)}' >> "$OUT"
}

for route in direct proxy; do
  record_probe "$route" cloudflare_trace "https://$HOST/cdn-cgi/trace"
  record_probe "$route" speedtest_probe "https://speed.cloudflare.com/__down?bytes=65536"
done

round=1
while (( round <= ROUNDS )); do
  for size in "${SIZE_LIST[@]}"; do
    case "$size" in *K) factor=1024; n=${size%K};; *M) factor=$((1024*1024)); n=${size%M};; *G) factor=$((1024*1024*1024)); n=${size%G};; esac
    bytes=$((n * factor))
    file="/tmp/prophet-bench-upload-$bytes.bin"
    if [[ ! -f "$file" ]]; then dd if=/dev/zero of="$file" bs=1M count=$(((bytes+1048575)/1048576)) status=none; truncate -s "$bytes" "$file"; fi
    if (( round % 2 )); then routes=(direct proxy); else routes=(proxy direct); fi
    for route in "${routes[@]}"; do
      record_transfer "$route" download "$size" "$bytes" ""
      record_transfer "$route" upload "$size" "$bytes" "$file"
    done
  done
  round=$((round + 1))
done

python3 - "$OUT" "$SUMMARY" <<'PY'
import json, math, sys
source, target = sys.argv[1:3]
rows = [json.loads(line) for line in open(source, encoding="utf-8") if line.strip()]
groups = {}
for row in rows:
    if row.get("type") != "transfer" or row.get("status") != "ok" or row.get("mbps") is None:
        continue
    key = "/".join((row["route"], row["direction"], row["payload"]))
    groups.setdefault(key, []).append(row)
def percentile(values, p):
    values = sorted(values)
    return values[max(0, math.ceil(p * len(values)) - 1)] if values else None
summary = {"schema": 2, "samples": len(rows), "successful_groups": {}}
for key, items in groups.items():
    speeds = [x["mbps"] for x in items]
    tt = [x["total_s"] for x in items if x["total_s"] is not None]
    summary["successful_groups"][key] = {
        "n": len(items), "median_mbps": round(percentile(speeds, .5), 3),
        "p95_mbps": round(percentile(speeds, .95), 3),
        "median_total_s": round(percentile(tt, .5), 4) if tt else None,
        "median_ttfb_s": round(percentile([x["ttfb_s"] for x in items if x["ttfb_s"] is not None], .5), 4)
            if any(x["ttfb_s"] is not None for x in items) else None
    }
summary["failed_transfers"] = sum(1 for x in rows if x.get("type")=="transfer" and x.get("status")!="ok")
with open(target, "w", encoding="utf-8") as f: json.dump(summary, f, indent=2)
print(json.dumps(summary, indent=2))
PY
echo "Benchmark complete: $OUT ; summary: $SUMMARY"
