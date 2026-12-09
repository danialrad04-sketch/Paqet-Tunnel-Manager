#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
[[ $EUID == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
role=${1:-}
mode=${2:-}
case $role:$mode in
    migrate:iran|migrate:outside)
        if systemctl is-active --quiet telegram-paqet-bot.service; then
            echo 'Existing Telegram Paqet monitor detected on this node.'
        fi
        if [[ $mode == iran ]] && systemctl is-active --quiet paqet-telegram-store.service; then
            echo 'An interactive controller is running in Iran. Stop its polling before moving this bot to the outside server.' >&2
            exit 1
        fi
        bash "$src/../install-web.sh"
        default_scope=sales
        [[ $mode != outside ]] || default_scope=monitor
        bash "$src/install.sh" node "$default_scope"
        if [[ $mode == iran ]]; then
            echo 'The Iran node is ready. Set up the private SSH forward and retrieve the pairing code for the outside installer.'
        else
            bash "$src/install.sh" controller migrate
            echo 'The controller is ready. Open the existing bot and send /start with the owner account.'
        fi
        exit
        ;;
esac
case $role in
    pairing-code)
        exec /usr/bin/python3 -B "$src/setup.py" pairing-code
        ;;
    owner)
        [[ -s /etc/paqet-telegram/config.json ]] || { echo 'Install the outside controller first.' >&2; exit 1; }
        previous=$(mktemp /etc/paqet-telegram/.owner-backup.XXXXXX)
        trap 'rm -f -- "$previous"' EXIT
        cp -- /etc/paqet-telegram/config.json "$previous"
        /usr/bin/python3 -B "$src/setup.py" owner
        if ! systemctl restart paqet-telegram-store.service; then
            mv -f -- "$previous" /etc/paqet-telegram/config.json
            systemctl restart paqet-telegram-store.service
            exit 1
        fi
        ;;
    retire-legacy)
        systemctl disable --now telegram-paqet-bot.service
        ;;
    node)
        if ! grep -Fq 'from telegram_node import start_node' /opt/paqet-panel/panel.py; then
            echo 'Install this release of the web panel on this node first.' >&2
            exit 1
        fi
        if [[ ! -e /etc/paqet-panel/telegram-node.json ]]; then
            if [[ -n $mode ]]; then
                /usr/bin/python3 -B "$src/setup.py" node --scope "$mode"
            else
                /usr/bin/python3 -B "$src/setup.py" node
            fi
        fi
        systemctl restart paqetpanel.service
        /usr/bin/python3 - <<'PY'
import http.client,json
from pathlib import Path
cfg=json.loads(Path('/etc/paqet-panel/telegram-node.json').read_text())
import time
for attempt in range(10):
    try:
        conn=http.client.HTTPConnection('127.0.0.1',cfg.get('port',8766),timeout=10)
        conn.request('POST','/node',b'{"operation":"health"}',{'Authorization':'Bearer '+cfg['key'],'Content-Type':'application/json'})
        if conn.getresponse().status==200:
            print('Node adapter ready')
            break
    except OSError:
        pass
    time.sleep(1)
else:
    raise SystemExit('Node adapter did not pass its health check')
PY
        ;;
    controller)
        apt-get update
        apt-get install -y postgresql python3-psycopg python3-pil tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng
        systemctl start postgresql
        if ! id paqet-telegram >/dev/null 2>&1; then
            useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin paqet-telegram
        fi
        if [[ $(runuser -u postgres -- psql -Atc "SELECT 1 FROM pg_roles WHERE rolname='paqet-telegram'") != 1 ]]; then
            runuser -u postgres -- createuser --no-createdb --no-createrole --no-superuser paqet-telegram
        fi
        if [[ $(runuser -u postgres -- psql -Atc "SELECT 1 FROM pg_database WHERE datname='paqet_telegram'") != 1 ]]; then
            runuser -u postgres -- createdb --owner=paqet-telegram paqet_telegram
        fi
        install -d -m 0755 /opt/paqet-telegram
        install -m 0644 "$src"/{worker,store,mini,card,setup}.py "$src"/{schema,card_schema}.sql /opt/paqet-telegram/
        if [[ ! -e /etc/paqet-telegram/config.json ]]; then
            setup_role=controller
            [[ $mode != migrate ]] || setup_role=migrate-controller
            /usr/bin/python3 -B /opt/paqet-telegram/setup.py "$setup_role"
        fi
        install -m 0644 "$src/paqet-telegram-store.service" /etc/systemd/system/
        systemctl daemon-reload
        systemctl restart paqet-telegram-store.service
        systemctl is-active --quiet paqet-telegram-store.service
        systemctl enable paqet-telegram-store.service
        if [[ $mode == migrate ]] && systemctl is-active --quiet telegram-paqet-bot.service; then
            systemctl disable --now telegram-paqet-bot.service
        fi
        ;;
    *) echo 'Usage: sudo bash telegram/install.sh node|controller|migrate iran|migrate outside|owner|pairing-code|retire-legacy' >&2; exit 2 ;;
esac
