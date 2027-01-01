# Package the add-on for AnkiWeb / GitHub releases.
#
# `make dist` zips the runtime files (no tests/docs/CI, no meta.json, no
# caches) into build/card-browser.ankiaddon — files at the zip root, the
# layout Anki's installer expects. manifest.json makes the file installable
# directly (File > Import); AnkiWeb assigns its own id on upload.

dist:
	rm -rf build
	mkdir -p build
	zip -r -q build/card-browser.ankiaddon \
		__init__.py manifest.json config.json config.md LICENSE \
		core decks rendering sidebar tray viewer web \
		-x "*/__pycache__/*" -x "*.pyc"
	@unzip -l build/card-browser.ankiaddon | tail -1

.PHONY: dist
