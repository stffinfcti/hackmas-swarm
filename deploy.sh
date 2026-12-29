#!/bin/sh
# Puts the three machines on Fly Sprites. Needs the fly CLI, signed in, and a settings.json
# (copy settings.example.json and fill in your two connectors).
#   ./deploy.sh            all three
#   ./deploy.sh page       only the public page's files, nothing restarts
set -eu
cd "$(dirname "$0")"
ORG=${ORG:-$(sed -n 's/.*"organization": *"\([^"]*\)".*/\1/p' .sprite)}
LEAD=sprite-alpha
HOME_DIR=/home/sprite/three-wise-machines

send() { # machine, files...
    machine=$1; shift
    COPYFILE_DISABLE=1 tar --no-xattrs --exclude __pycache__ -cz "$@" |
        fly sprites exec -o "$ORG" -s "$machine" -- sh -c "mkdir -p $HOME_DIR && tar -xz --no-same-owner -C $HOME_DIR"
}

if [ "${1:-}" = page ]; then
    send $LEAD page
    exit
fi

for pair in sprite-alpha:Caspar sprite-beta:Melchior sprite-gamma:Balthazar; do
    (
        machine=${pair%%:*}; name=${pair##*:}
        send "$machine" wise page settings.json
        fly sprites services register -o "$ORG" "$machine" work --port 8081 --cwd $HOME_DIR -e PYTHONUNBUFFERED=1 \
            --description "$name takes a part of a question and proves facts" -- python3 -m wise.worker --name "$name"
        fly sprites services restart -o "$ORG" "$machine" work # the new files count from here on
        echo "$name is on $machine"
    ) &
done
wait

fly sprites services register -o "$ORG" $LEAD http --port 8080 --cwd $HOME_DIR -e PYTHONUNBUFFERED=1 \
    --description "The public page and the lead" -- python3 -m wise.lead --keep /home/sprite/wise-sky
fly sprites services restart -o "$ORG" $LEAD http

# Only the lead may knock on the workers' door. No password: Fly checks who is calling.
fly sprites labels add -o "$ORG" lead $LEAD
fly sprites labels add -o "$ORG" worker sprite-alpha sprite-beta sprite-gamma
fly sprites grants create -o "$ORG" lead-to-workers --service work --source-label lead --target-label worker || echo "(the grant is already there)"
fly sprites config update $LEAD -o "$ORG" --url-auth public
