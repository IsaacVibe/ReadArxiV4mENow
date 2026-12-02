#!/usr/bin/env bash
# Source this file, then call raven_find_node PROJECT_DIR.
# Never source shell profiles: GUI launchers may have a minimal PATH.
raven_node_works() {
    command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 || return 1
    node -e 'const [m,n] = process.versions.node.split(".").map(Number); process.exit((m === 20 && n >= 19) || (m === 22 && n >= 12) || m > 22 ? 0 : 1)' >/dev/null 2>&1 &&
        npm --version >/dev/null 2>&1
}

raven_find_node() {
    # zsh otherwise rejects unmatched version-manager globs before trying any path.
    if [ -n "${ZSH_VERSION:-}" ]; then
        setopt local_options nonomatch
    fi
    local project="$1" candidate original_path="$PATH"
    if [ -n "${RAVEN_NODE_BIN:-}" ]; then
        export PATH="$RAVEN_NODE_BIN:$original_path"
        raven_node_works && return 0
        export PATH="$original_path"
        return 1
    fi
    raven_node_works && return 0
    for candidate in \
        "$project/.runtime/node/bin" \
        "$HOME/.local/bin" "$HOME/.volta/bin" \
        /opt/homebrew/bin /usr/local/bin \
        /opt/homebrew/opt/node@22/bin /usr/local/opt/node@22/bin \
        "${NVM_DIR:-$HOME/.nvm}"/versions/node/*/bin \
        "${FNM_DIR:-$HOME/Library/Application Support/fnm}"/node-versions/*/installation/bin \
        "$HOME/.local/share/fnm"/node-versions/*/installation/bin; do
        [ -x "$candidate/node" ] && [ -x "$candidate/npm" ] || continue
        export PATH="$candidate:$original_path"
        raven_node_works && return 0
    done
    export PATH="$original_path"
    return 1
}
