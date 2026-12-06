#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APPS_DIR="${HOME}/.local/share/applications"

chmod +x "${PROJECT_DIR}/bin/kinstall" "${PROJECT_DIR}/bin/kinstall-gui"

mkdir -p "${BIN_DIR}" "${APPS_DIR}"

ln -sf "${PROJECT_DIR}/bin/kinstall" "${BIN_DIR}/kinstall"
ln -sf "${PROJECT_DIR}/bin/kinstall-gui" "${BIN_DIR}/kinstall-gui"

cat > "${APPS_DIR}/kinstall.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Kali Universal Installer
Comment=Install and manage .deb, .tar.gz, .zip, .AppImage, .rpm, and Linux apps
Exec=${BIN_DIR}/kinstall-gui %f
Icon=system-software-install
Terminal=false
Categories=System;Utility;PackageManager;
MimeType=application/vnd.debian.binary-package;application/x-tar;application/gzip;application/x-compressed-tar;application/x-xz-compressed-tar;application/x-bzip-compressed-tar;application/zip;application/x-7z-compressed;application/x-iso9660-appimage;application/x-rpm;
StartupWMClass=kinstall-gui
EOF

chmod 755 "${APPS_DIR}/kinstall.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APPS_DIR}" >/dev/null 2>&1 || true
fi

echo "Installed kinstall CLI -> ${BIN_DIR}/kinstall"
echo "Installed kinstall GUI -> ${BIN_DIR}/kinstall-gui"
echo "Created desktop launcher -> ${APPS_DIR}/kinstall.desktop"

case ":${PATH}:" in
    *":${BIN_DIR}:"*)
        echo "PATH already includes ${BIN_DIR}. You can run 'kinstall' or 'kinstall-gui' right away."
        ;;
    *)
        echo ""
        echo "NOTE: ${BIN_DIR} is not in your PATH yet."
        echo "Add it to ~/.zshrc (Kali default) or ~/.bashrc:"
        echo "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc && source ~/.zshrc"
        ;;
esac
