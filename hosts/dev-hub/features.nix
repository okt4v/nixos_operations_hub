# Feature switches for this host. Flip one with `hub feature` (menu) or
# `hub feature on|off <name>`, then `hub switch`. One flag per line.
{
  keyboard = true; # Caps = Esc/Ctrl, Space layer (kanata)
  dev = true; # docker, direnv, compilers, editors' tooling
  lab = true; # disposable lab VMs on an isolated network
  hack = true; # `hack` boot profile: VPN kill switch, random MAC
  play = true; # Steam and games
  meetings = true; # noise-suppressed mic, OBS virtual camera
  minutes = true; # `minutes`: record a call, transcribe it locally
  snapshots = true; # hourly /home snapshots (snapper)
  power = true; # automatic power profiles, battery estimates
  hibernate = true; # swapfile: suspend turns into hibernate after 2h, and on a critical battery
  firmware = true; # `hub firmware`: BIOS and device firmware updates (fwupd)
  oom = true; # stop a runaway process before the machine freezes (earlyoom)
  wifiwatch = true; # `wifiwatch`: logs when wifi is connected but no traffic gets through
  batteryAlert = true; # notifications for low and critical battery
  nightlight = true; # `night`: warmer screen by button, or `night auto` after sunset; off after every boot
  splash = true; # graphical boot (logo, spinner, passphrase) and the login in the palette's colours
  timezone = false; # the clock follows your location (geoclue)
  boxes = false; # distrobox: other distributions as containers
  phone = true; # KDE Connect: clipboard, files, the phone as touchpad and keyboard; Android: notifications too
  mail = true; # terminal mail (aerc) and unread count; needs secret `icloud`
  calendar = true; # iCloud calendar sync; needs secret `icloud`
  browser = true; # Zen (and Firefox, an app) with extensions and privacy settings from this repo
  computeruse = true; # Claude can see and use the screen once you press Super+Shift+Escape (`computer`)
  nspire = true; # TI-Nspire CX II calculator: files, screenshots, scripts, backup (`nspire`, hub Nspire)
  ai = false; # local LLM (ollama); several GB
  freeai = true; # OmniRoute on 127.0.0.1:20128 (started when asked, stops when idle): free AI tiers for learn's easy tasks
  backupExternal = false; # restic to a USB drive labelled `bak`
  backupHomelab = false; # daily restic to a homelab server; set hub.backup.homelab.repo first
  backupCloud = false; # daily restic to cloud storage; needs secrets `restic-cloud-*`
  freshRoot = false; # / is wiped at every boot; read modules/fresh-root.nix, run `hub passwd` first
  secureBoot = false; # Secure Boot + TPM unlock; see docs/INSTALL.md first
  remoteUnlock = false; # unlock the disk over SSH at boot (ethernet); see modules/remote-unlock.nix
}
