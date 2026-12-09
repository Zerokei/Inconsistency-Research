#!/bin/sh
set -eu

experiment_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
docker_wrapper="$experiment_dir/tools/docker.sh"
image="actaint-baseline:10-02cb5ee"
compiler_dir="$experiment_dir/.runtime/solc-select"
# solc-select 1.0.4 stores artifacts under VIRTUAL_ENV when invoked via uv.
container_compiler_dir="/opt/actaint-env/.venv/.solc-select"

case "${1:-}" in
    build)
        exec sh "$docker_wrapper" build --platform linux/amd64 \
            -f "$experiment_dir/environment/Dockerfile" -t "$image" "$experiment_dir"
        ;;
    install-compilers)
        mkdir -p "$compiler_dir"
        exec sh "$docker_wrapper" run --rm --platform linux/amd64 \
            --mount "type=bind,src=$compiler_dir,dst=$container_compiler_dir" \
            --mount "type=bind,src=$experiment_dir/tools,dst=/prep,readonly" \
            --mount "type=bind,src=$experiment_dir/environment/compiler-download-plan.v2.json,dst=/plan.json,readonly" \
            "$image" /prep/install_compilers.py --plan /plan.json
        ;;
    check)
        set -- /prep/check_environment.py
        while IFS= read -r version; do
            case "$version" in
                ''|*[!0-9.]*) printf '%s\n' 'Invalid compiler version in inventory' >&2; exit 1 ;;
            esac
            set -- "$@" --compiler "$version"
        done < "$experiment_dir/environment/compiler-versions.txt"
        exec sh "$docker_wrapper" run --rm --platform linux/amd64 --network none \
            --mount "type=bind,src=$compiler_dir,dst=$container_compiler_dir,readonly" \
            --mount "type=bind,src=$experiment_dir/tools,dst=/prep,readonly" \
            "$image" "$@"
        ;;
    *)
        printf '%s\n' 'Usage: sh tools/environment.sh {build|install-compilers|check}' >&2
        exit 2
        ;;
esac
