# peek

Open a dev server that runs on a box as a local app window (Super+Shift+L).

    peek                 box picker (skipped when the focused window is a `box: <name>` terminal),
                         then a picker of the TCP ports listening on that box, with process names
    peek <box> <port>    straight there
    peek ls | peek stop [port|all]

A port bound to localhost on the box is tunnelled with `ssh -N -L` and opened as
`http://localhost:<port>` (same port number when free, so OAuth redirects and cookies written
for localhost keep working). A port bound to all interfaces is opened directly over the
tailnet. Tunnels stay up until `peek stop`. Ports in `PEEK_SKIP_PORTS` (ssh, dns, ...) are hidden.

Needs: boxes (hosts file), fzf; `omarchy-launch-webapp` for the app window.
