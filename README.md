<p align="center"><img src="assets/pdfolio.png" width="104" alt="PDFolio icon"></p>
<h1 align="center">PDFolio</h1>
<p align="center">A visual PDF organiser for macOS, Windows, Linux and Android. Your files stay on your device.</p>
<p align="center">
  <a href="https://github.com/daverage/PDFolio/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/daverage/PDFolio?color=08786e"></a>
  <a href="https://github.com/daverage/PDFolio/actions/workflows/release.yml"><img alt="Build status" src="https://github.com/daverage/PDFolio/actions/workflows/release.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="GNU AGPL v3" src="https://img.shields.io/badge/license-AGPLv3-233e62"></a>
</p>

Drop in PDFs or photos, move thumbnails into order and export a new document. PDFolio can also straighten scans, make them searchable and flag pages worth reviewing before you share. No account, browser, cloud service or AI model is required.

![PDFolio showing ten pages from a sample coastal study with pages two and three selected](assets/workspace.png)

## Download

| Platform | Download | Install |
| --- | --- | --- |
| macOS · Apple Silicon | [**DMG**](https://github.com/daverage/PDFolio/releases/latest/download/PDFolio-macOS-arm64.dmg) | Open the image and drag PDFolio into Applications. |
| Windows · x64 | [**ZIP**](https://github.com/daverage/PDFolio/releases/latest/download/PDFolio-Windows-x64.zip) | Extract the entire folder, then open PDFolio.exe. Keep the supporting files beside it. |
| Linux · x64 | [**tar.gz**](https://github.com/daverage/PDFolio/releases/latest/download/PDFolio-Linux-x64.tar.gz) | Extract the archive and run `./PDFolio/PDFolio` from a desktop session. Built on Ubuntu 22.04. |
| Android 8.0+ · preview | [**APK**](https://github.com/daverage/PDFolio/releases/latest/download/PDFolio-Android-preview.apk) | Open the APK on your device and allow installation when asked. See [Android notes](android/README.md). |

The desktop downloads include English OCR data and the Python runtime. [Source code](https://github.com/daverage/PDFolio/releases/latest/download/PDFolio-source.zip), [checksums](https://github.com/daverage/PDFolio/releases/latest/download/SHA256SUMS.txt) and notes are on the [release page](https://github.com/daverage/PDFolio/releases/latest).

The macOS build uses ad hoc signing and is not notarised. The Windows build is unsigned. Your OS may warn when opening either. Check a download against **SHA256SUMS.txt** using `shasum -a 256` on macOS, `Get-FileHash` in PowerShell or `sha256sum` on Linux.

**Print to PDFolio.** Print from any app on Android, macOS or Windows and the pages arrive in PDFolio with their layout intact. See the [user guide](docs/GUIDE.md#print-to-pdfolio).

**Updates.** From 0.9.0 each app checks GitHub once a day for a newer version and asks before installing it. The check sends nothing about you or your documents, and you can turn it off (**More** on desktop, **About PDFolio** on Android). Apart from that, the only network use is on Android, when you choose to download another text recognition language.

The Android preview covers everyday page work: scan with the camera, clean up and make scans searchable, combine, reorder and split, sign, redact and password-protect, then save as PDF, images or text. See the [Android notes](android/README.md).

## What it does

- **Organise** pages from PDFs and photos: merge, split, reorder, rotate, crop and extract.
- **Clean up scans** and make them searchable with offline OCR.
- **[Convert and extract](docs/GUIDE.md#convert-and-extract)** editable Word paragraphs, Excel tables, plain text and embedded pictures. No Microsoft Office needed ([design and tests](docs/CONVERSION.md)).
- **[Assist](docs/GUIDE.md#offline-assist)** finds possible duplicates, blank pages and sensitive text from plain-English requests.
- **[Fix accessibility](docs/GUIDE.md#fix-accessibility)** lets you review headings, image descriptions and reading order on supported PDFs.
- **Export** with compression, page numbers, metadata removal and password protection.

## First document

1. **Add files** or drop PDFs, JPEGs and PNGs into the window. Drag a page to the green line to move it. Adjust **Size** to fit more pages and double-click to preview.
2. **Select pages** with Shift for a range or Command/Ctrl for individual pages. Choose **Extract pages** to save only the selection. **Split before** starts a new file at each selected page after page one. Selecting pages 3 and 6 produces pages 1–2, 3–5 and 6 onwards.
3. **Export PDF** saves the whole arrangement. Preview the quality and size, choose metadata and privacy settings, and optionally set a new opening password.

| Where to look | What you can do |
| --- | --- |
| **Convert & extract** | Preview editable DOCX, XLSX, plain text or embedded pictures for all or selected pages. |
| **More** | Save a project, edit page steps, crop, restore scans, run OCR, interleave stacks, redact or split by bookmark. |
| **Assist** | Review possible duplicates and blank pages, compare PDFs, inspect reading order, find sensitive text and suggest sections. Try “remove blank pages and compress below 5 MB”. |
| **Document health** | Inspect tags, language, titles and document structure. Export a report or run an optional PDF/UA check. |
| **Export PDF** | Compare adaptive compression settings, try a file-size target, number pages and set AES-256 password protection. |

**[Read the user guide](docs/GUIDE.md)** for detailed workflows, supported checks and optional integrations. To reopen a saved `.folio` project, first add the same unchanged original files. Project files contain plain-text editing instructions and source names, so treat them as private.

### Before sharing

- Keep the originals. Reassembly can change tags, forms and links, and rewriting can invalidate signatures. Set a new password to encrypt an export, even if the input required one.
- Cropping hides content. Use redaction to flatten the edited page and inspect the resulting file for other copies. Check OCR, accessibility hints and sensitive-data matches manually.
- Assist runs locally. Optional veraPDF validation uses a temporary unencrypted copy. Optional signing uses your installed pyHanko executable.

## Run from source

Use CPython 3.11 and a virtual environment. On Linux install the Qt desktop libraries listed in the [build workflow](.github/workflows/release.yml).

```sh
git clone https://github.com/daverage/PDFolio.git
cd PDFolio
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

In Windows PowerShell, create the environment with `py -3.11 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1`. For OCR, place [eng.traineddata](https://github.com/tesseract-ocr/tessdata_fast/blob/main/eng.traineddata) in a local `tessdata` directory or point `TESSDATA_PREFIX` at your language data.

### Test and package

```sh
ruff check . && ruff format --check .
python -m unittest -v
python app.py --self-test
python -m pip install pyinstaller==6.17.0
python build.py
```

The self-test needs English OCR data. Build on the target platform. Open `dist/PDFolio.app` on macOS or keep the entire `dist/PDFolio` directory on Windows and Linux. On Apple Silicon run `./package-mac.sh` to create the DMG locally.

[GitHub Actions](https://github.com/daverage/PDFolio/actions) builds the three archives, tests each frozen application and publishes only after all three succeed. Releases use the version in [VERSION](VERSION) and notes in [RELEASE.md](docs/RELEASE.md). [Report a bug](https://github.com/daverage/PDFolio/issues) with your OS, PDFolio version and steps to reproduce. Avoid uploading private documents.

## Licence and acknowledgements

PDFolio by [Andrzej Marczewski](https://github.com/daverage) is released under the [GNU Affero General Public License v3](LICENSE). The app icon and sample coastal study shown above were created for PDFolio. Third-party software retains its own licences.

| Project | Role | Licence and notices |
| --- | --- | --- |
| [Python](https://www.python.org/) | Runtime | [PSF licence](https://docs.python.org/3/license.html) |
| [Qt for Python / PySide6](https://code.qt.io/cgit/pyside/pyside-setup.git/) | Desktop interface, Qt and Shiboken | [Qt open-source licensing](https://www.qt.io/licensing/open-source-lgpl-obligations) |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) and [MuPDF](https://mupdf.com/) by Artifex | PDF rendering, editing and encryption | [AGPL v3](LICENSE) |
| [pypdf](https://github.com/py-pdf/pypdf) | PDF content stream parsing and tagging | [BSD 3-Clause](licenses/LICENSE-pypdf.txt) |
| [python-docx](https://github.com/python-openxml/python-docx) | Editable Word documents | [MIT](licenses/LICENSE-python-docx.txt) |
| [XlsxWriter](https://github.com/jmcnamara/XlsxWriter) | Excel workbooks | [BSD 2-Clause](licenses/LICENSE-XlsxWriter.txt) |
| [lxml](https://lxml.de/) and [typing extensions](https://github.com/python/typing_extensions) | Word document dependencies | [lxml notices](licenses/LICENSE-lxml.txt), [PSF licence](licenses/LICENSE-typing-extensions.txt) |
| [NumPy](https://numpy.org/) | Numerical operations | [BSD and bundled notices](licenses/LICENSE-numpy.txt) |
| [OpenCV](https://opencv.org/) and [OpenCV Python](https://github.com/opencv/opencv-python) | Scan processing and image comparisons | Apache 2.0, [MIT wrapper](licenses/LICENSE-opencv.txt), [third-party notices](licenses/LICENSE-opencv-third-party.txt) |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) and [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) | OCR and English model | [Apache 2.0](licenses/LICENSE-tesseract.txt) |
| [PyInstaller](https://pyinstaller.org/) | Desktop packaging | [GPL with bootloader exception](https://pyinstaller.org/en/stable/license.html) |

Optional integrations [veraPDF](https://verapdf.org/) and [pyHanko](https://github.com/MatthiasValvekens/pyHanko) are installed separately.
