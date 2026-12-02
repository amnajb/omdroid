#!/bin/bash
# Omdroid guest: user-level AI dev toolchain + agent integration.
# Never touches pacman/system libs (pinned Hyprland ABI). Idempotent; rerun safe.
set -uo pipefail
B=$HOME/.local/bin; mkdir -p "$B" "$HOME/.local/opt" "$HOME/.cache/omdroid-setup"
T=$HOME/.cache/omdroid-setup
export PATH="$B:$HOME/.local/share/mise/shims:$PATH"
log(){ printf '\n== %s\n' "$*"; }

# gh_asset OWNER/REPO REGEX -> download url of latest release asset matching regex
gh_asset(){ curl -fsSL "https://api.github.com/repos/$1/releases/latest" | python3 -I -c '
import json,re,sys
d=json.load(sys.stdin); r=re.compile(sys.argv[1])
for a in d["assets"]:
    if r.search(a["name"]): print(a["browser_download_url"]); break' "$2"; }

fetch_tar(){ # repo regex binary-name-in-archive
  local url; url=$(gh_asset "$1" "$2") || return 1; [ -n "$url" ] || { echo "no asset for $1"; return 1; }
  echo "$url"; rm -rf "$T/x"; mkdir -p "$T/x"
  curl -fsSL "$url" -o "$T/a" || return 1
  case "$url" in *.zip) python3 -I -m zipfile -e "$T/a" "$T/x";; *) tar -xf "$T/a" -C "$T/x";; esac
  local f; f=$(find "$T/x" -type f -name "$3" | head -1); [ -n "$f" ] || { echo "no $3 in archive"; return 1; }
  install -m755 "$f" "$B/$3"
}

log ripgrep;  command -v rg  >/dev/null || fetch_tar BurntSushi/ripgrep 'aarch64-unknown-linux-(gnu|musl)\.tar\.gz$' rg
log fzf;      command -v fzf >/dev/null || fetch_tar junegunn/fzf 'linux_arm64\.tar\.gz$' fzf
log gh;       command -v gh  >/dev/null || fetch_tar cli/cli 'linux_arm64\.tar\.gz$' gh
log codex;    command -v codex >/dev/null || { fetch_tar openai/codex '^codex-aarch64-unknown-linux-musl\.tar\.gz$' 'codex-aarch64-unknown-linux-musl' && mv "$B/codex-aarch64-unknown-linux-musl" "$B/codex"; }
log mise;     command -v mise >/dev/null || { url=$(gh_asset jdx/mise 'linux-arm64-musl$'); [ -n "$url" ] || url=$(gh_asset jdx/mise 'linux-arm64$'); echo "$url"; curl -fsSL "$url" -o "$B/mise" && chmod 755 "$B/mise"; }
log neovim;   command -v nvim >/dev/null || { url=$(gh_asset neovim/neovim 'nvim-linux-arm64\.tar\.gz$'); echo "$url"; rm -rf "$HOME/.local/opt/nvim"; mkdir -p "$HOME/.local/opt/nvim" && curl -fsSL "$url" | tar -xz -C "$HOME/.local/opt/nvim" --strip-components=1 && ln -sfn "$HOME/.local/opt/nvim/bin/nvim" "$B/nvim"; }
log node;     command -v node >/dev/null || { mise use -g node@lts && mise reshim; }
log uv;       command -v uv >/dev/null || fetch_tar astral-sh/uv 'uv-aarch64-unknown-linux-gnu\.tar\.gz$' uv
log claude;   command -v claude >/dev/null || curl -fsSL https://claude.ai/install.sh | bash
log gemini;   command -v gemini >/dev/null || npm install -g @google/gemini-cli >/dev/null 2>&1 || echo "gemini install failed (optional)"
mise reshim 2>/dev/null

# PATH for interactive + non-interactive shells
grep -q 'omdroid-ai-path' ~/.bashrc 2>/dev/null || sed -i '1i # omdroid-ai-path\nexport PATH="$HOME/.local/bin:$HOME/.local/share/mise/shims:$PATH"\n' ~/.bashrc

log agent-integration
omarchy-agent-skills-link || true
omarchy-agent-instructions 2>/dev/null || true
for d in ~/.agents/skills ~/.claude/skills ~/.codex/skills ~/.gemini/config/skills; do
  mkdir -p "$d"; [ "$d" = ~/.agents/skills ] || ln -sfn ~/.agents/skills/omdroid "$d/omdroid"
done

log versions
for c in claude codex gemini gh rg fzf nvim mise node npm uv git; do printf '%-7s %s\n' "$c" "$(command -v $c >/dev/null && ($c --version 2>&1 | head -1) || echo MISSING)"; done
