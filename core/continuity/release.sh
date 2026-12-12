# Sourced by the panel installer and by the standalone engine installer.
# The release is fetched from the same pinned checkout as the panel.
prepare_resume() {
    local source=$1 stage=$2 platform name
    case "$(uname -m)" in
        x86_64|amd64) platform=x86_64 ;;
        aarch64|arm64) platform=aarch64 ;;
        *) echo "Resume requires Linux amd64 or arm64." >&2; return 1 ;;
    esac
    name=paqet-resume-$platform
    mkdir -p "$stage"
    (cd "$source" && sha256sum --check --quiet --strict bin/SOURCES)
    gzip -dc -- "$source/bin/$name.gz" > "$stage/engine"
    awk -v file="$name" '$2 == file { print $1 "  engine" }' "$source/bin/SHA256SUMS" > "$stage/expected"
    (cd "$stage" && sha256sum --check --quiet --strict expected)
    install -m 0644 "$source/pqresume@.service" "$stage/unit"
    (cd "$stage" && sha256sum engine unit) > "$stage/manifest"
}

replace_resume_file() {
    local src=$1 dest=$2 mode=$3 tmp
    tmp=$(mktemp "${dest}.XXXXXX") || return
    if ! install -m "$mode" "$src" "$tmp" || ! mv -fT -- "$tmp" "$dest"; then
        rm -f -- "$tmp"
        return 1
    fi
}

install_resume() {
    local stage=$1 executable=$2 template=$3 config=$4 state=$5
    mkdir -p -- "${executable%/*}"
    if [[ ! -d $config ]]; then
        install -d -m 0711 "$config"
    fi
    if ! cmp -s "$stage/engine" "$executable" || [[ ! -x $executable || -L $executable ]]; then
        replace_resume_file "$stage/engine" "$executable" 0755
    fi
    replace_resume_file "$stage/unit" "$template" 0644
    [[ $(timeout 5 "$executable" --version) == "Paqet Resume 2" ]] ||
        { echo 'Resume executable did not pass startup verification.' >&2; return 1; }
    cmp "$template" "$stage/unit"
    replace_resume_file "$stage/manifest" "$state/resume.sha256" 0600
}
