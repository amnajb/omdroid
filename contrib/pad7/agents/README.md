# agents

Every Claude Code / codex session on every box in one list (Super+Shift+J):

    ? waiting  box-a   claude  shop-api    main:1.0   2m  Claude needs your permission to use Bash
    + done     box-b   claude  website     main:0.0  14m  Fixed the checkout redirect
    > running  box-a   codex   infra       main:3.1   6m

- The fzf preview shows the selected pane's screen (`tmux capture-pane` over ssh).
- Enter jumps: selects that tmux window/pane on the box, focuses the `box: <name>` window
  (opens it with `boxes` when it is not open). Ctrl-A opens every box with an agent that is
  waiting, done or failed. Ctrl-R reloads.
- `agents ls` / `agents json` print the list (for scripts, bars, other agents).

State comes from the state files `boxes-hook` writes (`boxes hooks install <box>`); sessions
whose pane closed or fell back to a shell are dropped. Boxes without hooks still list panes
running `claude`/`codex`, with unknown state. Boxes are read in parallel, 5 s timeout each.

Needs: boxes, python3, fzf on the tablet.
