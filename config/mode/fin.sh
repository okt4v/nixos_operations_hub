# fin — markets and money: vault open, quotes, ledger.
up() {
  on 1 kitty sh -c "'vault open && watch -c -n 60 mkt'"
  on 2 kitty fava-open
}
down() {
  pkill -f 'fava.* --port 5001' || true # nixpkgs wraps it: the process is .fava-wrapped
  sleep 0.5 # it holds the ledger open, and the vault would not close
  vault close || true
}
