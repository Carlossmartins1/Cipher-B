#!/bin/zsh
# Arranca Cipher-B Quant Lab: backend FastAPI (:8000) + frontend Next.js (:3000) en segundo plano
# y abre el dashboard en el navegador. Para detenerlo: Detener_Cipher_B.command
# (o, desde Terminal: ./Detener_Cipher_B.command).

set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
LOGS="$ROOT/logs"
RUN="$ROOT/.run"
mkdir -p "$LOGS" "$RUN"

BACKEND_PORT=8000
FRONTEND_PORT=3000
URL="http://localhost:$FRONTEND_PORT"

listening() { lsof -ti:"$1" -sTCP:LISTEN >/dev/null 2>&1; }

wait_for() { # url, segundos
  local i
  for i in $(seq 1 "$2"); do
    curl -sf -o /dev/null "$1" && return 0
    sleep 1
  done
  return 1
}

echo "=== Cipher-B Quant Lab ==="

# --- Node 22 vía nvm -----------------------------------------------------------------------
export NVM_DIR="$HOME/.nvm"
if [ -s "$NVM_DIR/nvm.sh" ]; then
  . "$NVM_DIR/nvm.sh"
  nvm use 22 >/dev/null 2>&1 || nvm install 22
  hash -r
fi
if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 20 ]; then
  echo "ERROR: se necesita Node >= 20 (instala nvm y ejecuta 'nvm install 22')."
  exit 1
fi

# --- Backend -------------------------------------------------------------------------------
if listening $BACKEND_PORT; then
  echo "• Backend ya en marcha en :$BACKEND_PORT"
else
  if [ ! -x "$ROOT/backend/.venv/bin/uvicorn" ]; then
    echo "• Creando entorno virtual del backend (solo la primera vez)…"
    python3 -m venv "$ROOT/backend/.venv" && \
      "$ROOT/backend/.venv/bin/pip" install -q -r "$ROOT/backend/requirements.txt" || exit 1
  fi
  echo "• Arrancando backend en :$BACKEND_PORT…"
  (cd "$ROOT/backend" && nohup .venv/bin/uvicorn app.main:app --port $BACKEND_PORT \
    >"$LOGS/backend.log" 2>&1 & echo $! >"$RUN/backend.pid")
fi

# --- Frontend ------------------------------------------------------------------------------
if listening $FRONTEND_PORT; then
  echo "• Frontend ya en marcha en :$FRONTEND_PORT"
else
  if [ ! -d "$ROOT/frontend/node_modules" ]; then
    echo "• Instalando dependencias del frontend (solo la primera vez)…"
    (cd "$ROOT/frontend" && npm install --silent) || exit 1
  fi
  echo "• Arrancando frontend en :$FRONTEND_PORT…"
  (cd "$ROOT/frontend" && nohup npm run dev -- --port $FRONTEND_PORT \
    >"$LOGS/frontend.log" 2>&1 & echo $! >"$RUN/frontend.pid")
fi

# --- Esperar y abrir -----------------------------------------------------------------------
echo "• Esperando a que respondan los servicios…"
if ! wait_for "http://localhost:$BACKEND_PORT/api/health" 60; then
  echo "ERROR: el backend no responde. Revisa $LOGS/backend.log"
  exit 1
fi
if ! wait_for "$URL" 120; then
  echo "ERROR: el frontend no responde. Revisa $LOGS/frontend.log"
  exit 1
fi

[ "${CIPHER_NO_BROWSER:-0}" = "1" ] || open "$URL"

cat <<EOF

✅ Cipher-B Quant Lab en marcha
   Dashboard : $URL
   API       : http://localhost:$BACKEND_PORT/docs
   Logs      : $LOGS/backend.log · $LOGS/frontend.log

⏹  Para detenerlo:
   - Doble clic en Detener_Cipher_B.command, o
   - En Terminal: "$ROOT/Detener_Cipher_B.command"

Puedes cerrar esta ventana: los servicios siguen funcionando en segundo plano.
EOF
