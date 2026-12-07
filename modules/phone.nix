# Phone link (KDE Connect): clipboard, files, phone as touchpad and keyboard,
# commands; with Android also notifications and media control. Pair once from
# the tray icon or `kdeconnect-cli --pair`. Opens ports 1714-1764 on the
# firewall; on untrusted wifi net-trust (network.nix) closes them again.
{ lib, pkgs, ... }:

let
  # sway has no RemoteDesktop portal, through which KDE Connect moves the pointer and types
  input = pkgs.writeShellScript "hub-phone-input" ''
    export GI_TYPELIB_PATH=${
      lib.makeSearchPath "lib/girepository-1.0" [
        pkgs.glib.out
        pkgs.gobject-introspection
      ]
    }
    export PATH=${lib.makeBinPath [ pkgs.wtype ]}
    exec ${pkgs.python3.withPackages (p: [ p.pygobject3 ])}/bin/python3 ${./phone-input.py}
  '';
  portal = pkgs.runCommand "hub-phone-portal" { } ''
    mkdir -p $out/share/xdg-desktop-portal/portals $out/share/dbus-1/services
    cat > $out/share/xdg-desktop-portal/portals/hub.portal <<END
    [portal]
    DBusName=org.freedesktop.impl.portal.desktop.hub
    Interfaces=org.freedesktop.impl.portal.RemoteDesktop;
    END
    cat > $out/share/dbus-1/services/org.freedesktop.impl.portal.desktop.hub.service <<END
    [D-BUS Service]
    Name=org.freedesktop.impl.portal.desktop.hub
    Exec=${input}
    END
  '';
  # "find my device" rings with a sound of KDE's that is not here: silence
  ring = pkgs.runCommand "hub-phone-ring" { } ''
    mkdir -p $out/share/sounds
    ln -s ${pkgs.sound-theme-freedesktop}/share/sounds/freedesktop/stereo/phone-incoming-call.oga \
      $out/share/sounds/Oxygen-Im-Phone-Ring.ogg
  '';
in
{
  programs.kdeconnect.enable = true;
  # Over a portal without libei (ours) KDE Connect makes every click a left
  # click, scrolls the wrong way round and loses emoji. And "find my device"
  # deletes its player (and mutes again) as soon as it starts to play, and
  # knows no outputs to unmute the first time; it now rings for 7 s, muted or not.
  # The warning of --replace-warn in a build log means upstream changed the
  # line: look again.
  programs.kdeconnect.package = pkgs.kdePackages.kdeconnect-kde.overrideAttrs (old: {
    postPatch = (old.postPatch or "") + ''
      substituteInPlace plugins/mousepad/waylandremoteinput.cpp \
        --replace-warn 'NotifyPointerButton(m_xdpPath, {}, BTN_LEFT, down)' 'NotifyPointerButton(m_xdpPath, {}, button, down)' \
        --replace-warn 'NotifyPointerAxis(m_xdpPath, {}, dx, dy)' 'NotifyPointerAxis(m_xdpPath, {}, dx, dy * -1)' \
        --replace-warn 'for (const QChar character : key)' 'for (const uint character : key.toUcs4())' \
        --replace-warn 'xkb_utf32_to_keysym(character.unicode())' 'xkb_utf32_to_keysym(character)'
      substituteInPlace plugins/findthisdevice/findthisdeviceplugin.cpp \
        --replace-warn 'playingChanged, player, &QObject::deleteLater)' \
          'playingChanged, player, [player](bool on) { if (!on) player->deleteLater(); })' \
        --replace-warn 'player->setAudioOutput(audioOutput);' \
          'player->setAudioOutput(audioOutput); audioOutput->setParent(player); player->setLoops(5);' \
        --replace-warn 'playbackStateChanged, this, [mutedSinks] {' \
          'playbackStateChanged, this, [mutedSinks](auto state) { if (state != QMediaPlayer::StoppedState) return;' \
        --replace-warn 'QString FindThisDevicePlugin::dbusPath() const' \
          'void FindThisDevicePlugin::connected() { PulseAudioQt::Context::instance(); }
      QString FindThisDevicePlugin::dbusPath() const'
      substituteInPlace plugins/findthisdevice/findthisdeviceplugin.h \
        --replace-warn 'QString dbusPath() const override;' 'QString dbusPath() const override; void connected() override;'
    '';
  });

  xdg.portal.extraPortals = [ portal ];
  xdg.portal.config.sway."org.freedesktop.impl.portal.RemoteDesktop" = "hub";
  environment.systemPackages = [ ring ];
}
