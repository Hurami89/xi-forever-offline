#!/bin/bash
# XI: Forever Offline relay server.
#
# Runs on a small rented Linux server (Ubuntu or Debian) that has a public IPv4 address. It joins your Tailscale
# network and passes the game's ports through to the phone that runs your world, so players on the internet (and the
# OPEN WORLDS list) reach your world at this server's address, even when your home internet can't take incoming
# connections (Starlink and other shared-address internet).
#
# Run it as root:   sudo bash xifo-relay.sh 100.x.y.z     (the phone's Tailscale address, shown in the XIFO Server app)
# Run it again any time to change the phone's address. To undo everything:   sudo bash xifo-relay.sh remove

set -euo pipefail

PHONE="${1:-@@PHONE@@}"
TCP_PORTS="54001 54002 54230 54231 51220 51240 54100"
UDP_PORTS="54230"
CONF=/etc/xifo-relay.conf
APPLY=/usr/local/sbin/xifo-relay-apply
UNIT=/etc/systemd/system/xifo-relay.service

say() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "Run this as root: sudo bash $0 100.x.y.z"

if [ "$PHONE" = remove ]; then
    systemctl disable --now xifo-relay.service 2>/dev/null || true
    [ -x "$APPLY" ] && "$APPLY" clear || true
    rm -f "$APPLY" "$UNIT" "$CONF" /etc/sysctl.d/90-xifo-relay.conf
    systemctl daemon-reload
    echo "The relay is removed. (Tailscale is still installed: 'tailscale logout' and 'apt remove tailscale' remove it.)"
    exit 0
fi

if [[ ! "$PHONE" =~ ^100\.([0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || (( BASH_REMATCH[1] < 64 || BASH_REMATCH[1] > 127 )); then
    die "Give the phone's Tailscale address (100.x.y.z), as shown in the XIFO Server app: sudo bash $0 100.x.y.z"
fi

say "Installing what the relay needs"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq curl iptables ca-certificates >/dev/null
if ! command -v tailscale >/dev/null; then
    curl -fsSL https://tailscale.com/install.sh | sh
fi
systemctl enable --now tailscaled >/dev/null 2>&1 || true

if ! tailscale ip -4 >/dev/null 2>&1; then
    say "Sign this server in to Tailscale"
    echo "Open the link below and sign in with the SAME Tailscale account as your phone."
    tailscale up --hostname xifo-relay
fi
tailscale ip -4 >/dev/null 2>&1 || die "Tailscale didn't connect. Run this script again."

echo "PHONE=$PHONE" > "$CONF"
echo "net.ipv4.ip_forward=1" > /etc/sysctl.d/90-xifo-relay.conf

cat > "$APPLY" <<APPLYEOF
#!/bin/bash
# Sets (or with "clear", removes) the XIFO relay's port forwarding. Started at boot by xifo-relay.service.
. $CONF
TCP_PORTS="$TCP_PORTS"
UDP_PORTS="$UDP_PORTS"
APPLYEOF
cat >> "$APPLY" <<'APPLYEOF'
mode="${1:-}"
ext=$(ip -4 route show default | awk '{for (i = 1; i < NF; i++) if ($i == "dev") {print $(i + 1); exit}}')
for t in "nat PREROUTING XIFO_IN" "nat POSTROUTING XIFO_OUT" "filter FORWARD XIFO_FWD"; do
    set -- $t
    iptables -t "$1" -D "$2" -j "$3" 2>/dev/null || true
    iptables -t "$1" -D "$2" -i "$ext" -j "$3" 2>/dev/null || true
    iptables -t "$1" -F "$3" 2>/dev/null || true
    iptables -t "$1" -X "$3" 2>/dev/null || true
done
[ "$mode" = clear ] && exit 0
[ -n "$ext" ] || { echo "no internet interface found" >&2; exit 1; }
sysctl -qw net.ipv4.ip_forward=1
iptables -t nat -N XIFO_IN
iptables -t nat -N XIFO_OUT
iptables -N XIFO_FWD
for p in $TCP_PORTS; do
    iptables -t nat -A XIFO_IN -p tcp --dport "$p" -j DNAT --to-destination "$PHONE"
done
for p in $UDP_PORTS; do
    iptables -t nat -A XIFO_IN -p udp --dport "$p" -j DNAT --to-destination "$PHONE"
done
# The phone answers the relay, which hands the answer back to the player.
iptables -t nat -A XIFO_OUT -d "$PHONE" -o tailscale0 -j MASQUERADE
iptables -A XIFO_FWD -d "$PHONE" -o tailscale0 -j ACCEPT
iptables -A XIFO_FWD -s "$PHONE" -i tailscale0 -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -t nat -I PREROUTING 1 -i "$ext" -j XIFO_IN
iptables -t nat -I POSTROUTING 1 -j XIFO_OUT
iptables -I FORWARD 1 -j XIFO_FWD
# A firewall on this server (ufw) must let the ports in too.
if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
    for p in $TCP_PORTS; do ufw allow "$p/tcp" >/dev/null; done
    for p in $UDP_PORTS; do ufw allow "$p/udp" >/dev/null; done
    ufw route allow out on tailscale0 >/dev/null 2>&1 || true
fi
APPLYEOF
chmod 755 "$APPLY"

cat > "$UNIT" <<UNITEOF
[Unit]
Description=XI: Forever Offline relay (passes the game's ports to the phone over Tailscale)
After=network-online.target tailscaled.service
Wants=network-online.target tailscaled.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStartPre=/bin/sleep 5
ExecStart=$APPLY
ExecStop=$APPLY clear

[Install]
WantedBy=multi-user.target
UNITEOF
systemctl daemon-reload
systemctl enable xifo-relay.service >/dev/null 2>&1
systemctl restart xifo-relay.service

say "Checking the way to the phone"
if tailscale ping -c 3 --timeout 5s "$PHONE" >/dev/null 2>&1; then
    echo "The phone answers over Tailscale."
else
    echo "The phone didn't answer over Tailscale yet. Make sure the Tailscale app on the phone is connected and"
    echo "signed in to the same account; the relay keeps working once it is."
fi

ext=$(ip -4 route show default | awk '{for (i = 1; i < NF; i++) if ($i == "dev") {print $(i + 1); exit}}')
pub=$(ip -4 -o addr show dev "$ext" scope global | awk '{split($4, a, "/"); print a[1]; exit}')
case "$pub" in
    10.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*|192.168.*|100.6[4-9].*|100.[7-9][0-9].*|100.1[01][0-9].*|100.12[0-7].*|"")
        pub=$(curl -4 -fsS --max-time 8 https://ifconfig.me 2>/dev/null || true) ;;
esac

say "The relay is ready"
echo "In the XIFO Server app: Server > Status > Players connect over > A relay server, and type:"
echo
printf '        \033[1;32m%s\033[0m\n' "${pub:-the public IPv4 address of this server}"
echo
echo "Then restart your world. If your provider has a firewall in its website, let these in:"
echo "  TCP $TCP_PORTS"
echo "  UDP $UDP_PORTS"
echo "Tip: in the Tailscale admin page, turn off key expiry for xifo-relay so it never needs signing in again."
