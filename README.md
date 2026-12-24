# PDFolio

A local desktop PDF organiser built with Python, Qt (PySide6 Essentials) and PyMuPDF. No browser, account or upload is required.

## Install on Apple Silicon

Open **release/PDFolio-Mac-arm64-v4.dmg**, quit the old app, then drag PDFolio into Applications and replace the previous copy. The build is locally ad hoc signed and has not been notarised. Only open a copy you trust.

## PDFolio 4 · Offline Assist

Open files, then choose **Assist**. Analysis runs in a cancellable local process. It does not connect to Ollama, a cloud model or any network service. The app uses English text patterns, visual measurements and existing document text. For image-only pages, first select the scans and run OCR under More.

- **Review** shows candidate blank pages, similar pages, possible skew, spreads, cropped content, invisible text and annotations. Click a finding to see the page. Check specific fixes and inspect the plan before applying. Compare another PDF side-by-side by page number. Similarity scores compare low-resolution previews, so verify small details. Orientation checking uses English OCR at four angles and skips uncertain results.
- **Reading order** overlays numbered blocks and highlights potential problems with headings, small text, list structure and light text. Images appear after text blocks. Contrast assumes a light background. Use the extracted sequence to compare with the proposed order. These are approximate checks, not a screen reader or a tag editor.
- **Privacy** highlights possible email addresses, telephone numbers, UK National Insurance numbers, postcodes, IPv4 addresses and payment card numbers. Check each box before redacting. Cleanup is available on export. Verify a saved PDF by entering a phrase. PDFolio checks extracted text, metadata, PDF objects and English OCR on visible pages and supported embedded images. It can miss unusual encodings, cropped content and attachments. Review the export independently.
- **Sections** suggests boundaries using title size, category changes, blank separators and page numbering. Edit names by double-clicking. Select starting pages before splitting. Use heading suggestions for inferred bookmark levels, one bookmark per selected page. Check names before sharing as they may contain private text.
- **Summary** selects sentences from the original, ranks keywords and lists repeated headers or footers. The local report can contain document excerpts. Treat it as sensitive.
- **Commands** lists the supported English phrases. Try “remove blank pages and compress below 5 MB”. The parser accepts only listed operations and asks for review. It does not interpret text inside PDFs as commands.

## Scans and reversible edits

Select one or more pages and choose **More → Restore scans or crop**. Use the slider to compare estimated results on the first selection. Straightening, shadow correction, border removal, noise filtering, contrast, monochrome and A4 fitting flatten selected pages at 200 dpi. These operations can remove details and existing searchable text. Check the result and rerun OCR if needed. Crop and split-spread modes change the visible box only. Content outside it can be recovered.

**More → Save project** stores a .folio file containing source filenames, checksums, page order, bookmark labels and edit parameters. Keep the original files. To reopen, add those same files, unlock any protected ones, then choose **More → Open project**. Opening replaces the arrangement and can be undone. Project files are plain text. They omit PDF data and passwords but may contain sensitive labels. Only load projects you trust. Export settings and undo history are session-only.

Select one page and choose **More → Edit steps** to drag steps into a new order or uncheck them. Replaying starts from the original. Redacted pages lock this editor so earlier transformations cannot shift redaction boxes.

## Arrange

Drop PDFs, JPEGs and PNGs on the window or choose Add files. Drag a page to the green line. Shift selects a range and Command (Ctrl on Windows/Linux) adds individual pages. Double-click to preview. Use Rotate, Earlier, Later, Remove, Undo and Redo or open **More** for the following actions.

- Duplicate pages, add a blank after the selection, reverse a range or the whole document, select odd or even pages, and rotate left.
- Interleave exactly two sources before other edits. Reverse the second stack if your scanner delivered the backs last-to-first.
- Replace a page’s bookmarks with one top-level bookmark or clear them. Split at a bookmark level or every N pages.
- Run OCR on selected textless pages. The Mac image includes English data. To supply other languages set TESSDATA_PREFIX to your Tesseract traineddata folder before launch. OCR renders at 200 dpi and flattens forms, annotations and links. Check recognition manually.
- Redact one page by drawing black boxes. Leave a margin and scroll to inspect the whole page. The edited page becomes a 200 dpi image, removing its underlying text and objects. The original, other copies of the page, metadata, comments elsewhere and undo history may still hold sensitive information. Inspect the exported PDF separately before sharing.
- Sign a finished, unencrypted PDF as a separate file using the optional [pyHanko CLI](https://docs.pyhanko.eu/en/latest/cli-guide/signing.html) and a PKCS#12 identity. Choose the trusted installed executable when prompted. The passphrase goes to its standard input. Verify the signature in a reader. Editing after signing invalidates signatures.

## Document Health

Inspect the current arrangement before export settings. Select a finding and choose Review pages to highlight affected pages. OCR scans selects all textless scan candidates. Text order shows extracted text. Fix on export opens the Document tab. Reports are plain text. Check the final exported file separately by opening it in a fresh session.

The checks look for a title, language, structure tree, standard headings, direct figure descriptions, pale text, candidate scans, possible blanks, matching page previews, image resolution, document information, script indicators, embedded files and annotations. Colour checks assume light backgrounds. Thumbnails can miss small differences. These are screening hints, not a security audit or accessibility certification. Review reading order, semantic structure, contrast and meaningful descriptions manually.

Optional **PDF/UA** runs an installed [veraPDF CLI](https://docs.verapdf.org/cli/validation/) with a UA-1 or UA-2 profile. Select the trusted launcher if it is outside PATH. A temporary unencrypted copy is used. Only machine-verifiable requirements are assessed. Neither third-party CLI is bundled.

## Export

- Export PDF saves the arrangement. Extract selected saves highlighted pages. Split before selected starts a new PDF at each selected page after page 1. Select all for one PDF per page. Split files use Part-001.pdf and subsequent names. Existing parts are never overwritten.
- **Adaptive compression** in Quality evaluates supported RGB images individually. It skips masks and likely line art, tests JPEG candidates using structural similarity, and compares page renders and text before accepting a smaller file. Compression may produce little or no savings. Use Original in the preview to compare.
- **Quality** offers original quality, balanced, small, custom and an integer MB limit per output. Fit retries at progressively lower resolutions down to 72 dpi. If the limit cannot be met, export stops. Preview & size renders one output, with zoom and page navigation. The comparison uses a fresh original-quality export of the same arrangement. Page numbers restart per file.
- **Document** controls title, language, document metadata, annotations, attachments and script cleanup. Changing title discards XMP. Removing annotations can remove highlights and unapplied redaction marks. Cleanup is not a guarantee that every trace of sensitive information or active content is gone.
- **Password** sets AES-256 encryption with optional printing and editing permissions. Readers can ignore permissions. Leaving the password empty produces unencrypted output even for a protected input. Use only files you are authorised to modify.

An intact single source keeps its PDF structure where possible. Reassembly uses the first source’s document information and language, remaps page bookmarks and may lose tags, links, forms, attachments and other document-level features. All rewrites may invalidate signatures. Large exports may take time and memory. Sources and edit history remain in memory until exit. Closing discards unsaved edits.

## Run from source

Use 64-bit CPython 3.11 on each target system. Create a fresh environment in the project folder.

    python3 -m venv .venv
    source .venv/bin/activate

On Windows PowerShell use these two commands instead.

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1

Then on any platform run

    python -m pip install -r requirements.txt
    python app.py

On Linux use a desktop installation with Qt's system display dependencies (including libxcb-cursor0 on Debian/Ubuntu).

## Test and package

Run on each target OS and architecture separately inside the activated environment.

    python -m unittest
    python -m pip install pyinstaller==6.17.0
    python build.py

Open dist/PDFolio.app on macOS. Keep the entire dist/PDFolio directory together on Windows and Linux and run PDFolio.exe or PDFolio respectively.

For the Mac installer, use a fresh .venv with the build dependencies above and English Tesseract data available, then run ./package-mac.sh on macOS. The packaging script stages a separate build and includes a source archive. The executable accepts --self-test to exercise OCR, password export and basic editing.

## Licensing

PDFolio source is licensed under GNU AGPL v3, see LICENSE. Dependencies retain their own licences. Image processing uses NumPy and OpenCV. See LICENSE-numpy.txt and LICENSE-opencv*.txt for notices. These include [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (AGPL v3), [Qt for Python](https://code.qt.io/cgit/pyside/pyside-setup.git/) (LGPL/GPL), Python, PyInstaller and [Tesseract English data](https://github.com/tesseract-ocr/tessdata) (Apache 2.0). Before public redistribution, review third-party notices and corresponding-source requirements for your build.
