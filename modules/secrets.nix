# Secrets with sops-nix. One age key, yours, decrypts everything:
#   ~/.config/sops/age/keys.txt   (keep a copy in KeePassXC)
# `hub sec` creates the key on first use and opens secrets/secrets.yaml.
# A secret only has to exist once a feature that declares it is switched on.
{
  inputs,
  config,
  lib,
  ...
}:

{
  imports = [ inputs.sops-nix.nixosModules.sops ];

  # hub.cal.enable = true; once the secret `icloud` (app-specific password)
  # is in secrets/secrets.yaml. Calendar sync starts by itself after that.
  options.hub.cal.enable = lib.mkEnableOption "calendar sync (CalDAV, from the user file)";

  config.assertions = [
    {
      assertion = config.hub.cal.enable -> config.hub.user.email != "" && config.hub.user.mail.caldav != "";
      message = "Feature calendar: set email and mail.caldav in users/${config.hub.user.name}.nix.";
    }
  ];

  config.sops = {
    age.keyFile = "${config.hub.user.home}/.config/sops/age/keys.txt";
    # From a service after the file systems are mounted, not the activation script: that runs in the initrd at
    # boot, before /home (and so the key) is there, and every boot came up without its secrets until a switch
    useSystemdActivation = true;
    # only read when a switched-on feature declares a secret
    defaultSopsFile =
      if builtins.pathExists ../secrets/secrets.yaml then
        ../secrets/secrets.yaml
      else
        throw "A feature you switched on (mail, calendar, a backup) needs secrets: run `hub sec`, add them (docs/INSTALL.md), git add secrets/secrets.yaml, then switch again.";
    secrets.icloud = lib.mkIf config.hub.cal.enable { owner = config.hub.user.name; };
  };
}
