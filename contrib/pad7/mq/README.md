# mq — MarQo from the keyboard

    mq              picker of everything that needs attention (Super+Shift+K). `*` = needs you.
                    Enter opens the item in MarQo as an app window, Ctrl-S captures a spark.
    mq capture      one-line spark prompt in a small floating terminal (Super+N)
    mq spark <text> | mq spark --clip      add a spark from the shell / the clipboard
    mq attention | work | campaigns | ideas | chats | brief | whoami | tools
    mq watch        toast when something new needs you (approval waiting, post sent back,
                    task for you, unread chat); click opens the right page

## Auth

`mq` talks to one endpoint only, `<url>/api/mcp` (the same JSON-RPC endpoint MarQo offers AI
connections), with a personal token:

1. MarQo -> Settings -> AI connections -> create a token. Read-only is enough for everything
   except `spark`/`capture`; tick write access only if you want those.
2. `mq login` asks for the server URL and the token (not echoed), checks it with `whoami`, and
   writes `~/.config/mq/config` with mode 600. `mq` refuses a config readable by others and
   refuses plain http (except localhost).

The only writing call `mq` makes is `add_spark`. `mq call <tool>` refuses anything outside a
read-only list unless `--write` is given. Approving, scheduling and publishing do not exist on
that endpoint at all. Sparks captured offline wait in `~/.local/state/mq/outbox.jsonl` and go
out with the next capture or `mq flush`.

## Toasts

After `mq login` works, add to `~/.config/hypr/autostart.lua`:

    hl.on("hyprland.start", function() hl.exec_cmd("$HOME/.local/bin/mq watch") end)

It checks every 10 minutes (`--every MIN`), 4 requests per check.

Needs: python3; fzf for the picker; wl-paste for `--clip`.
