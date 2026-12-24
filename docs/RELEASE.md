## PDFolio 0.7.0

PDFolio is a visual PDF organiser for macOS, Windows, Linux and Android. Your files stay on your device: no account, cloud service or AI model is required.

### New on Android

- **Scan with the camera:** drag the corners to the page and PDFolio straightens it.
- **Split:** before selected pages, every N pages or one file per page.
- **Sign:** draw your signature and place it on a page (a picture, not a digital certificate).
- **Smaller files and passwords:** shrink pictures, open protected PDFs and password-protect what you save.
- **Pick up where you left off**, duplicate pages, insert blank pages and name your files.

**Updating the Android app:** uninstall the earlier preview first. Each preview build is signed with a new development key. Save your work before uninstalling.

### On desktop

Organise pages, clean up and OCR scans, convert to Word and Excel, find duplicates and sensitive text, fix accessibility and export with compression and passwords. The desktop apps have no functional changes since 0.6.0.

### Pick a download

| Asset | How to start |
| --- | --- |
| **PDFolio-macOS-arm64.dmg** | Apple Silicon Macs. Drag PDFolio into Applications. |
| **PDFolio-Windows-x64.zip** | Extract the entire folder and launch PDFolio.exe. |
| **PDFolio-Linux-x64.tar.gz** | Extract and run `./PDFolio/PDFolio`. Built on Ubuntu 22.04. |
| **PDFolio-Android-preview.apk** | Android 8.0 or later. A development-signed preview. |

The Mac app is ad hoc signed and not notarised. Windows binaries are unsigned. SHA256SUMS.txt contains checksums for the named downloads. PDFolio-source.zip contains the source and licences. The [Android preview](https://github.com/daverage/PDFolio/blob/main/android/README.md) does not include OCR, conversion, redaction or accessibility tools.

Keep your original documents. To resume a saved project, add the same original files and open the .folio file from More. Review redactions and document health results manually. The optional veraPDF and pyHanko tools are not included.

[User guide](https://github.com/daverage/PDFolio/blob/v0.7.0/docs/GUIDE.md) · [Issues](https://github.com/daverage/PDFolio/issues)
