# Everything personal about one person. A host uses it with
#   hub.user = import ../../users/oktav.nix;
# (modules/user.nix lists every field and its default). Someone else: copy
# this file to users/<login>.nix, change the values, point a host at it.
{
  name = "oktav";
  fullName = "Oktavian";
  email = "oktavianmayer@icloud.com";
  git.name = "okt4v";
  sshKeys = [ ../secrets/oktav.pub ];
  # iCloud; the app-specific password is the sops secret `icloud`
  mail = {
    imap = "imap.mail.me.com:993";
    smtp = "smtp.mail.me.com:587";
    sent = "Sent Messages";
    drafts = "Drafts";
    trash = "Deleted Messages";
    caldav = "https://caldav.icloud.com/";
  };
  weather = {
    city = "Vienna";
    lat = "48.21";
    lon = "16.37";
  };
}
