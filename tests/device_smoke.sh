#!/usr/bin/env bash
# Real-device smoke test: installs an APK on a phone, opens every game from the home screen, and fails on a crash.
#   tests/device_smoke.sh build/luna-spell-car.apk 10.0.11.116:5555                 adb on this machine
#   tests/device_smoke.sh --ssh katana build/luna-spell-car.apk 10.0.11.116:5555    adb on another machine
# Screenshots go to docs/screenshots/device/. Options, exit codes and what it does to the phone: --help
exec python3 "$(dirname "${BASH_SOURCE[0]}")/device_smoke.py" "$@"
