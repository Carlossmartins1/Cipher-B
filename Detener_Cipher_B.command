#!/bin/zsh
# Detiene el backend (:8000) y el frontend (:3000) de Cipher-B Quant Lab.

ROOT="$(cd "$(dirname "$0")" && pwd)"
RUN="$ROOT/.run"

stop_port() { # puerto, nombre
  local pids
  pids=$(lsof -ti:"$1" -sTCP:LISTEN 2>/dev/null)
  if [ -n "$pids" ]; then
    echo "$pids" | xargs kill 2>/dev/null
    sleep 1
    pids=$(lsof -ti:"$1" -sTCP:LISTEN 2>/dev/null)
    [ -n "$pids" ] && echo "$pids" | xargs kill -9 2>/dev/null
    echo "⏹  $2 detenido (:$1)"
  else
    echo "•  $2 no estaba en marcha (:$1)"
  fi
}

stop_port 8000 "Backend"
stop_port 3000 "Frontend"

# Procesos envoltorio (npm) que pudieran quedar
for f in "$RUN"/*.pid(N); do
  kill "$(cat "$f")" 2>/dev/null
  rm -f "$f"
done

echo "Listo."
