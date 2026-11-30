# Mail in the terminal: aerc, talking IMAP directly (nothing is synced to
# disk). The account comes from the user file (users/<name>.nix: email,
# mail.imap/smtp/sent; written by home/apps.nix); the password is the same
# app-specific secret `icloud` the calendar uses. `email --bar` feeds the
# unread count in the bar.
{ config, pkgs, ... }:

{
  assertions = [
    {
      assertion = config.hub.user.email != "" && config.hub.user.mail.imap != "" && config.hub.user.mail.smtp != "";
      message = "Feature mail: set email, mail.imap and mail.smtp in users/${config.hub.user.name}.nix.";
    }
  ];
  sops.secrets.icloud.owner = config.hub.user.name;
  environment.systemPackages = [ pkgs.aerc ];
}
