#!/bin/sh
set -eu

experiment_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
config_dir="$experiment_dir/.runtime/docker-config"
mkdir -p "$config_dir"
if [ ! -f "$config_dir/config.json" ]; then
    printf '%s\n' '{"auths":{}}' > "$config_dir/config.json"
fi

# The anonymous configuration must still be able to find Docker Desktop's
# installed BuildKit plugin; it does not import its credential configuration.
desktop_buildx="/Applications/Docker.app/Contents/Resources/cli-plugins/docker-buildx"
if [ -x "$desktop_buildx" ] && [ ! -e "$config_dir/cli-plugins/docker-buildx" ]; then
    mkdir -p "$config_dir/cli-plugins"
    ln -s "$desktop_buildx" "$config_dir/cli-plugins/docker-buildx"
fi

if [ -n "${ACTAINT_DOCKER_HOST:-}" ]; then
    docker_host="$ACTAINT_DOCKER_HOST"
elif [ -S "$HOME/.docker/run/docker.sock" ]; then
    docker_host="unix://$HOME/.docker/run/docker.sock"
else
    docker_host="unix:///var/run/docker.sock"
fi

exec docker --config "$config_dir" --host "$docker_host" "$@"
