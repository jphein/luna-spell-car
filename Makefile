# Luna's Spell Car — development cycle
#   make dev        live-reload server at http://localhost:8000 (also on your LAN for the tablet's browser)
#   make test       static checks + browser smoke tests (Playwright/Chromium)
#   make apk        build build/luna-spell-car.apk at the version in VERSION
#   make plane      play the real APK on an Android emulator in airplane mode (tests/plane_mode.py)
#   make install    adb install -r onto a connected tablet (USB or `adb connect <ip>:5555`)
#   make device-smoke PHONE=<ip>:5555 [ADB_SSH=host]   open every game of the built APK on a real phone
#   make deploy     deploy the Spell Car server to Cloudflare Workers (worker/README.md)
#   make server     run the self-hosted Python version of the server from server/.env
#   make release    bump version (PART=patch|minor|major), roll CHANGELOG, test, build, commit, tag
VERSION := $(shell cat VERSION)
PART ?= patch
PY ?= python3

.PHONY: plane build dev check test apk install release clean hooks server test-worker worker-dev deploy device-smoke
build:
	$(PY) web/build.py
dev:
	$(PY) tools/dev.py
check: build
	$(PY) tools/check.py
test: check
	$(PY) tests/test_build.py
	$(PY) tests/test_server.py
	if [ -d worker/node_modules ]; then SPELLCAR_IMPL=worker $(PY) tests/test_server.py; fi
	if command -v node >/dev/null; then node tests/test_worker_health.mjs; fi
	$(PY) tests/test_device_smoke.py
	$(PY) tests/smoke.py
apk:
	./build_apk.sh
plane:       # the real app on an emulator (or a connected x86_64 device) in airplane mode
	ABIS=x86_64 DEBUGGABLE=1 ./build_apk.sh
	$(PY) tests/plane_mode.py
install: apk
	adb install -r build/luna-spell-car.apk
device-smoke:
	tests/device_smoke.sh build/luna-spell-car.apk $(PHONE)
release:
	$(PY) tools/release.py $(PART)
	$(MAKE) test apk
	git add -A && git commit -qm "Release v$$(cat VERSION)" && git tag "v$$(cat VERSION)"
	@echo "Released v$$(cat VERSION) -> build/luna-spell-car.apk"
hooks:
	printf '#!/bin/sh\nmake -s check\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
clean:
	rm -rf build dist android/assets
server:
	$(PY) server/spellcar_server.py
test-worker:
	cd worker && [ -d node_modules ] || (cd worker && npm install --silent)
	SPELLCAR_IMPL=worker $(PY) tests/test_server.py
worker-dev:
	cd worker && npx wrangler dev
deploy:
	cd worker && ./deploy.sh
