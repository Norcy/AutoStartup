#!/bin/bash
set -euo pipefail

source_dir="$(cd "$(dirname "$0")" && pwd)"
app="$1"
executable="FolderReader"
entitlements="Reader.entitlements"
identifier="com.norcy.AutoStartup.reader"
display_name="AutoStartup Folder Reader"
if [[ "${2:-}" == "script" ]]; then
    executable="ScriptReader"
    entitlements="ScriptReader.entitlements"
    identifier="com.norcy.AutoStartup.script-reader"
    display_name="AutoStartup Script Reader"
fi
mkdir -p "$app/Contents/MacOS"
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "https://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleIdentifier</key>
    <string>$identifier</string>
    <key>CFBundleExecutable</key>
    <string>$executable</string>
    <key>CFBundleName</key>
    <string>$display_name</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSUIElement</key>
    <true/>
</dict>
</plist>
PLIST
/usr/bin/xcrun swiftc -module-cache-path "${TMPDIR:-/tmp}/autostartup-swift-cache" \
    "$source_dir/FolderReader.swift" -o "$app/Contents/MacOS/$executable"
/usr/bin/codesign --force --sign - --entitlements "$source_dir/$entitlements" "$app"
/usr/bin/codesign --verify --strict "$app"
