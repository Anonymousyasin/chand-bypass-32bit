#!/data/data/com.termux/files/usr/bin/bash
# chand bypass 32-bit - one line termux installer
# usage: curl -fsSL https://raw.githubusercontent.com/Anonymousyasin/chand-bypass-32bit/main/install.sh | bash
set -e

REPO_RAW="https://raw.githubusercontent.com/Anonymousyasin/chand-bypass-32bit/main"
TARGET="${HOME}/chand_bypass.py"

echo "[*] updating package lists"
pkg update -y >/dev/null 2>&1 || true

echo "[*] installing python, firefox, geckodriver"
pkg install -y python firefox geckodriver

if ! command -v chromium-browser >/dev/null 2>&1; then
    echo "[*] chromium not found - installing chromium + chromedriver (optional engine)"
    pkg install -y chromium chromedriver || true
fi

echo "[*] fetching chand_bypass.py"
rm -f "${TARGET}" 2>/dev/null || true
if command -v curl >/dev/null 2>&1; then
    curl -fsSL "${REPO_RAW}/chand_bypass.py" -o "${TARGET}"
else
    wget -q "${REPO_RAW}/chand_bypass.py" -O "${TARGET}"
fi
chmod +x "${TARGET}" 2>/dev/null || true

mkdir -p /sdcard/AUTO_CREATE_CHAND 2>/dev/null || true

echo
echo "[+] installed to ${TARGET}"
echo "[+] run it with:"
echo "    cd \$HOME && python chand_bypass.py"
