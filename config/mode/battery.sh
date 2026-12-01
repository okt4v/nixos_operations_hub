# battery — stretch a charge: `energy saver` (power-saver profile, screen at
# 30%, unused bluetooth and idle heavy services off). Leaving restores them.
up() { energy saver >/dev/null; }
down() { energy balanced >/dev/null; }
