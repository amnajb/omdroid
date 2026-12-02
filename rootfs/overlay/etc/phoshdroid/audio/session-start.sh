#!/bin/bash
# The stock proot audio panel already calls this command; keep it on its PATH.
ln -sfn /etc/phoshdroid/audio/omarchy-proot-audio.py /usr/local/bin/omarchy-proot-audio

# ALSA clients (cliamp, and anything else built on oto/portaudio/SDL's ALSA path) get the
# image's default device, PipeWire's ALSA plugin - and no PipeWire daemon runs here, so
# they open nothing. The sound server is the host PulseAudio behind $PULSE_SERVER; point
# the ALSA default at it once the pulse plugin (alsa-plugins) is installed. A user's own
# /etc/asound.conf is left alone: only a file carrying the marker line is rewritten.
ASOUND=${OMDROID_ASOUND_CONF:-/etc/asound.conf}
MARK='# omdroid: ALSA default -> host PulseAudio'
if [ -e /usr/lib/alsa-lib/libasound_module_pcm_pulse.so ]; then
    if [ ! -e "$ASOUND" ] || grep -qxF "$MARK" "$ASOUND" 2> /dev/null; then
        new="$MARK
pcm.!default {
    type pulse
    hint.description \"Android audio (PulseAudio)\"
}
ctl.!default {
    type pulse
}"
        [ "$(cat "$ASOUND" 2> /dev/null)" = "$new" ] || printf '%s\n' "$new" > "$ASOUND"
    fi
fi

# cliamp, Omarchy's music player (SUPER+SHIFT+ALT+M, dock, launcher): a first-use installer
# under the command name, and the launcher row the upstream package would have shipped.
chmod 755 /etc/phoshdroid/audio/omdroid-cliamp 2> /dev/null
# Never over a real package (/usr/bin) or a file the user put at /usr/local/bin/cliamp.
if [ -f /etc/phoshdroid/audio/omdroid-cliamp ] && [ ! -e /usr/bin/cliamp ] &&
    { [ -L /usr/local/bin/cliamp ] || [ ! -e /usr/local/bin/cliamp ]; }; then
    ln -sfn /etc/phoshdroid/audio/omdroid-cliamp /usr/local/bin/cliamp
fi
DESKTOP=/usr/local/share/applications/cliamp.desktop
if [ ! -e /usr/share/applications/cliamp.desktop ] && [ ! -e "$DESKTOP" ]; then
    mkdir -p "${DESKTOP%/*}" && cat > "$DESKTOP" << 'EOF'
[Desktop Entry]
Name=cliamp
GenericName=Music Player
Comment=A retro terminal music player inspired by Winamp 2.x
Exec=cliamp
Icon=cliamp
Terminal=true
Type=Application
Categories=Audio;Music;Player;AudioVideo;ConsoleOnly;
Keywords=music;audio;player;terminal;tui;winamp;radio;podcast;
StartupNotify=false
EOF
fi
exit 0
