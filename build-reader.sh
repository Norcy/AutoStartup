#!/bin/bash
set -euo pipefail

source_dir="$(cd "$(dirname "$0")" && pwd)"
app="$1"
mkdir -p "$app/Contents/MacOS"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "https://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleIdentifier</key>
    <string>com.norcy.AutoStartup.reader</string>
    <key>CFBundleExecutable</key>
    <string>FolderReader</string>
    <key>CFBundleName</key>
    <string>AutoStartup Folder Reader</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSUIElement</key>
    <true/>
</dict>
</plist>
PLIST
/usr/bin/xcrun swiftc -module-cache-path "${TMPDIR:-/tmp}/autostartup-swift-cache" \
    "$source_dir/FolderReader.swift" -o "$app/Contents/MacOS/FolderReader"
/usr/bin/codesign --force --sign - --entitlements "$source_dir/Reader.entitlements" "$app"
/usr/bin/codesign --verify --strict "$app"
