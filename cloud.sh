#!/usr/bin/env bash
# Train on a rented Linux GPU box over SSH. The box details live in cloud.env.
#
#   ./cloud.sh run NAME ADAPTER [--smoke]
#                                   everything below in one go: build the adapter's data,
#                                   push, set up, train, wait, pull the result back.
#                                   ADAPTER is general or science (see config.toml)
#   ./cloud.sh check                GPU, memory and disk on the box
#   ./cloud.sh push                 copy code and data to the box
#   ./cloud.sh setup                install the Python packages there (once per box)
#   ./cloud.sh train NAME ADAPTER [--smoke]   start training in the background
#   ./cloud.sh status NAME          last lines of the training log
#   ./cloud.sh pull NAME            copy runs/NAME (adapter + GGUF) to the Mac
#   ./cloud.sh wipe                 delete my code, data and the model cache from the box
set -euo pipefail
cd "$(dirname "$0")"

[ -f cloud.env ] || { echo "Copy cloud.env.example to cloud.env and fill in the box's address."; exit 1; }
source cloud.env
: "${REMOTE:?set REMOTE in cloud.env, e.g. root@203.0.113.7}"
DIR="${REMOTE_DIR:-my_voice_cloud}"
SSH_OPTS="-p ${SSH_PORT:-22} -o StrictHostKeyChecking=accept-new ${SSH_KEY:+-i $SSH_KEY}"

remote() { ssh $SSH_OPTS "$REMOTE" "cd $DIR 2>/dev/null; $*"; }

check() {
    remote "nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; df -h ~ | tail -1; python3 --version"
}

push() {
    ssh $SSH_OPTS "$REMOTE" "mkdir -p $DIR"
    rsync -az -e "ssh $SSH_OPTS" \
        --exclude runs/ --exclude .venv/ --exclude __pycache__/ --exclude cloud.env \
        ./ "$REMOTE:$DIR/"
    echo "pushed to $REMOTE:$DIR"
}

setup() { remote "bash remote_setup.sh"; }

train() {
    local name="$1" adapter="$2" smoke="${3:-}"
    remote "mkdir -p runs/$name; nohup .venv/bin/python -u train.py --name $name --adapter $adapter $smoke > runs/$name/train.log 2>&1 & echo \$! > runs/$name/pid"
    echo "training started on the box; follow it with: ./cloud.sh status $name"
}

status() { remote "tail -n 25 runs/$1/train.log; ls runs/$1/DONE runs/$1/FAILED 2>/dev/null || true"; }

wait_for() {
    local name="$1"
    echo "waiting for runs/$name (checks once a minute)"
    while true; do
        sleep 60
        if remote "test -f runs/$name/DONE"; then echo; echo "finished"; return 0; fi
        if remote "test -f runs/$name/FAILED" || ! remote "kill -0 \$(cat runs/$name/pid) 2>/dev/null"; then
            echo; status "$name"; echo "training stopped with an error (log above)"; return 1
        fi
        remote "tail -n 1 runs/$name/train.log" | cut -c1-150
    done
}

pull() {
    mkdir -p "runs/$1"
    rsync -az --progress -e "ssh $SSH_OPTS" --exclude checkpoints/ "$REMOTE:$DIR/runs/$1/" "runs/$1/"
    echo "copied to runs/$1. Run it with: ./serve.sh $1"
}

wipe() {
    read -r -p "Delete $DIR and the Hugging Face cache on $REMOTE? [y/N] " answer
    [ "$answer" = "y" ] && remote "rm -rf ~/$DIR ~/.cache/huggingface" && echo "wiped"
}

case "${1:-}" in
    check) check ;;
    push) push ;;
    setup) setup ;;
    train) train "${2:?name}" "${3:?adapter}" "${4:-}" ;;
    status) status "${2:?name}" ;;
    pull) pull "${2:?name}" ;;
    wipe) wipe ;;
    run)
        name="${2:?name}" adapter="${3:?adapter (general or science)}"
        PY=.venv/bin/python; [ -x "$PY" ] || PY=python3   # needs Python 3.11+ for tomllib
        "$PY" build_dataset.py "$adapter"
        push
        remote "test -x .venv/bin/python" || setup
        train "$name" "$adapter" "${4:-}"
        wait_for "$name"
        pull "$name"
        ;;
    *) sed -n '2,16p' "$0"; exit 1 ;;
esac
