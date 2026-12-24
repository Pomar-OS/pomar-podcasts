#!/usr/bin/env bash
# Podcasts do Pomar OS (seguir programas e ouvir episódios, no jeito do app do macOS). Idempotente.
#   /usr/local/bin/macbook-podcasts                                    o app
#   /usr/local/share/pomar/podcasts/podcasts_dados.py                  feeds, OPML, busca, biblioteca, downloads
#   /usr/local/share/pomar/podcasts/amostra.py                         programas de amostra (só para os testes)
#   /usr/local/share/applications/macbook-podcasts.desktop e o ícone em hicolor (desenho próprio)
# Biblioteca e downloads de cada usuário em ~/.local/share/pomar/podcasts (não são apagados ao remover).
# Som pelo QtMultimedia (o mesmo da Música): python3-pyqt5.qtmultimedia + GStreamer.
# Uso (root): instalar.sh [usuário]        instalar.sh --remover
set -euo pipefail
AQUI=$(cd "$(dirname "$0")" && pwd)
[ "$(id -u)" = 0 ] || { echo "ERRO: execute como root" >&2; exit 1; }
APPS=/usr/local/share/applications
ICO=/usr/local/share/icons/hicolor/scalable/apps
LIB=/usr/local/share/pomar/podcasts
if [ "${1:-}" = --remover ]; then
  rm -rf /usr/local/bin/macbook-podcasts "$LIB" "$APPS/macbook-podcasts.desktop" "$ICO/macbook-podcasts.svg"
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "podcasts: removido (os programas e downloads ficam em ~/.local/share/pomar/podcasts)"; exit 0
fi
for pkg in python3-pyqt5.qtmultimedia gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-libav; do
  dpkg -s "$pkg" >/dev/null 2>&1 || DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$pkg" >/dev/null 2>&1 \
    || echo "AVISO: podcasts: $pkg não instalado"
done
install -Dm755 "$AQUI/podcasts.py" /usr/local/bin/macbook-podcasts
install -Dm644 "$AQUI/podcasts_dados.py" "$LIB/podcasts_dados.py"
install -Dm644 "$AQUI/amostra.py" "$LIB/amostra.py"
install -Dm644 "$AQUI/macbook-podcasts.desktop" "$APPS/macbook-podcasts.desktop"
install -Dm644 "$AQUI/macbook-podcasts.svg" "$ICO/macbook-podcasts.svg"
python3 -m py_compile /usr/local/bin/macbook-podcasts "$LIB/podcasts_dados.py" "$LIB/amostra.py"
rm -rf /usr/local/bin/__pycache__
gtk-update-icon-cache -q /usr/local/share/icons/hicolor 2>/dev/null || true
update-desktop-database "$APPS" 2>/dev/null || true
echo "podcasts: instalado"
