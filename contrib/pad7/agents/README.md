# agents

Every Claude Code / codex / Agy session across every box and the local tablet in one list (`Super+Shift+J`):

    ? waiting  box-a   claude  shop-api    omdroid w1:p1      [omdroid] Check PR
    + done     box-b   claude  website     main:0.0      14m  Fixed the checkout redirect
    > running  tablet  codex   infra       default w1:p1      Build check

- Reads **Herdr** agents directly across all running Herdr sessions (both remote boxes and local
  tablet, no hooks required) alongside **tmux / `boxes-hook`** sessions.
- The `fzf` preview shows the selected pane's recent output read-only (`herdr agent read --source
  recent` or `tmux capture-pane` over SSH).
- `Enter` jumps: focuses that Herdr agent or tmux pane and focuses/opens its `box: <name> · <sess>`
  window. `Ctrl-P` sends a confirm-gated prompt to a Herdr agent. `Ctrl-A` opens every waiting/done
  `(box, session)`. `Ctrl-R` reloads.
- `agents ls` / `agents json` print the list (for scripts, bars, other agents).

Needs: `boxes`, `python3`, `fzf` on the tablet.
