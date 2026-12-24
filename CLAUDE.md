# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

PDFolio: an offline, local-only visual PDF organiser (PySide6 + PyMuPDF) for macOS/Windows/Linux, plus a separate Android preview app in `android/`. No cloud services or AI models — features must stay fully offline. The exceptions are the opt-out update check and user-confirmed install (`pdfolio/updates.py`, Android `Updates.java`); and, on Android, a user-confirmed download of a pinned OCR language file (`Language.java`); neither may send anything about the user or their documents.

## Commands

Use CPython 3.11 in `.venv` (`python -m pip install -r requirements.txt`; versions are pinned).

```sh
python app.py                      # run from source
python -m unittest -v              # all tests (tests set QT_QPA_PLATFORM=offscreen themselves)
python -m unittest tests.test_studio.TestName.test_method   # single test
python app.py --self-test          # end-to-end smoke test; needs English OCR data
ruff check . && ruff format .      # lint/format (ruff.toml); CI pins ruff 0.17.8
python build.py                    # PyInstaller build (pyinstaller==6.17.0), output in dist/
./package-mac.sh                   # Apple Silicon: tests, build, self-test, DMG into release/
```

OCR needs `eng.traineddata` in a local `tessdata/` dir or via `TESSDATA_PREFIX` (`studio.tessdir()` resolves it; `build.py` bundles it).

Android (`android/`): OpenJDK 17, Gradle 8.9, SDK 35, `ANDROID_HOME` set; `gradle :app:testDebugUnitTest :app:assembleDebug`. There is no wrapper in the repo. On-device checks: install the app and androidTest APKs, then `adb shell am instrument -w com.daverage.pdfolio.test/com.daverage.pdfolio.DeviceCheck` (Android imaging cannot be unit tested).

## Architecture

- `app.py` → `pdfolio.desktop.main()` (calls `freeze_support()` first; Assist uses multiprocessing, which must work in frozen builds). `--self-test` lives in `desktop.main`.
- `desktop.py`: main window `Desk` and thumbnail `Grid`; the arrangement of pages from source documents. Dialogs (`ExportPanel`, `Health`, preview, redact, signing) are in `panels.py`; shared look/icons in `interface.py`.
- `imports.py` / Android `TextPdf.java`: turning added files into pages. Office files need an installed LibreOffice on desktop; Android hands Word documents on to be printed.
- `printing.py` / Android `Printing.java`: "Print to PDFolio". The printing app does the layout; PDFolio only receives a PDF (macOS PDF Services link, a Windows "Microsoft Print to PDF" printer on a file port, an Android print service).
- `studio.py`: core PDF processing. Editing produces new pages; source documents are never modified.
- `recipes.py`: `.folio` project files — plain-text, source-based edit instructions; projects must never open external paths.
- `vision.py` (OpenCV scan cleanup; coordinates are in displayed-page space) and `intelligence.py` (explainable heuristics: duplicates, blanks, sensitive text; page numbers are zero-based).
- `assist.py` + `commands.py`: Assist workspace. Natural-language requests map onto an allowlisted command catalogue (examples, search and parsing share one catalogue) — no arbitrary actions.
- `conversion.py` + `convert_ui.py`: offline DOCX/XLSX/text/image extraction from the arranged pages (design notes in `docs/CONVERSION.md`).
- `accessibility.py` + `repair_ui.py`: reviewable structure repairs applied to a separate copy. Never set a PDF/UA conformance identifier.

Self-update depends on release asset names and `SHA256SUMS.txt`; don't rename them. Android releases are signed from the `ANDROID_KEYSTORE_*` repository secrets — a different key would strand installed apps. `tests/check_frozen_update.py` checks the frozen swap in CI.

Version comes from `VERSION` (exposed as `pdfolio.__version__`, and used for the Android version); `build.py` stamps it into the macOS plist / Windows version info. CI (`.github/workflows/release.yml`) builds and self-tests all three platforms before publishing; release notes in `docs/RELEASE.md`. User-facing docs: `docs/GUIDE.md`.
