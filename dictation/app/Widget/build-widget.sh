#!/bin/bash
# Build the desktop widget into an app bundle, or draw it to pictures.
#
#   Widget/build-widget.sh <path to .app>
#   Widget/build-widget.sh --preview <folder>
#
# Run it before the app is signed, set W_SIGN to the app's own signing
# identity, and never sign the app with --deep: that drops the widget's sandbox
# and macOS then refuses to load it.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KIT="${WIDGET_KIT:-${ROOT}/Vendor/ClaudeMacWidget}"
COST="${WIDGET_COST:-${ROOT}/Vendor/ClaudeMacKit/AppCost.swift}"
# The newest SDK needs a plugin only full Xcode has; the one beside it does not.
OLD=/Library/Developer/CommandLineTools/SDKs/MacOSX26.sdk
if [[ -d "${OLD}" ]]; then export SDKROOT="${OLD}"; fi
source "${KIT}/build.sh"

W_MODULE=DictationWidget
W_ID=com.alcatraz.gcc-lm-dictate.widget
W_NAME="zdictator"
W_VERSION="$(tr -d '[:space:]' < "${ROOT}/../../VERSION")"
W_WORK="${W_WORK:-${TMPDIR:-/tmp}/dictation-widget}"
# dictate.py draws the icon into the app; the pictures borrow the installed one.
W_ICON="${HOME}/Applications/zdictator.app/Contents/Resources/AppIcon.icns"
W_READS=("/Library/Application Support/zdictator/widget/" "/Library/Application Support/sys-monitor/shared/")
W_INTENTS=()
W_SOURCES=("${ROOT}/Widget/VoiceWidget.swift" "${ROOT}/Widget/VoiceState.swift" "${KIT}/WidgetParts.swift" "${COST}")

if [[ "${1:-}" == "--preview" ]]; then
    widget_preview "${2:?a folder}" "${ROOT}/Widget/Preview.swift"
else
    widget_build "${1:?the path to an .app}"
fi
