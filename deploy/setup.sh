#!/usr/bin/env bash
# Prepares a new Ubuntu 24.04 server. Once, as root: bash setup.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "À lancer en root"; exit 1; }
[ -s /root/.ssh/authorized_keys ] || { echo "Aucune clé SSH installée : on ne coupe pas le mot de passe"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get upgrade -yq
apt-get install -yq docker.io docker-compose-v2 docker-buildx git ufw unattended-upgrades openssl curl

# Automatic security updates
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/20auto-upgrades

# SSH by key only, nothing else open
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' > /etc/ssh/sshd_config.d/00-soonsign.conf
sshd -t
systemctl reload ssh
ufw default deny incoming
ufw allow OpenSSH
ufw --force enable

# Building the site needs more than the memory of a small server
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 3G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

[ -d /opt/soonsign/.git ] || git clone https://github.com/Elvis-Houssou/Soon-Sign.git /opt/soonsign
echo "Serveur prêt. Ensuite : bash /opt/soonsign/deploy/configure.sh"
