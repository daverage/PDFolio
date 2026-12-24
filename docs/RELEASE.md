## PDFolio 0.10.1

PDFolio is a visual PDF organiser for macOS, Windows, Linux and Android. Your documents stay on your device: no account, cloud service or AI model is required.

- **New in 0.10.1: more files become PDF pages.** Open or share text, Markdown, CSV and log files. Android also takes a snippet of selected text, and offers to open a shared Word document so you can print it to PDFolio. Desktop also takes GIF, BMP, TIFF, SVG, EPUB, XPS and CBZ files.
- **Office files on desktop need [LibreOffice](https://www.libreoffice.org/) installed.** This conversion is new and has not been tried with real Office documents. Check the pages, and please report problems.
- **Print to PDFolio (0.10.0).** Print from any app and the pages arrive in PDFolio, laid out exactly as that app made them. On Android choose **⋮ → Print to PDFolio**; on Mac and Windows choose **More** and add it once. Not available on Linux.
- **Windows printing is new and has not been tried by hand.** It uses the built-in Microsoft Print to PDF driver and asks for administrator permission once. Keep PDFolio open while you print. Please report problems.
- **Android tools:** scan cleanup, text recognition (English built in, 26 more languages to download), redaction, get text or pictures, PDF to images and fronts + backs, on a start screen grouped by task.
- **Updates:** every app checks GitHub for a new version once a day and installs it only if you say so. Turn the check off from **More** on desktop or **About PDFolio** on Android.
- **Android start screen:** tap the app icon or press Back to return to it without losing your pages.

**Updating:** from 0.9.0 or later the app offers this update itself. Coming from 0.7.0 or earlier, install it by hand this once.

**On Android, uninstall any earlier preview first** (save your work before you do). Releases from 0.9.0 use a permanent signing key, so later updates install over the top.

### Pick a download

| Asset | How to start |
| --- | --- |
| **PDFolio-macOS-arm64.dmg** | Apple Silicon Macs. Drag PDFolio into Applications. |
| **PDFolio-Windows-x64.zip** | Extract the entire folder and launch PDFolio.exe. |
| **PDFolio-Linux-x64.tar.gz** | Extract and run `./PDFolio/PDFolio`. Built on Ubuntu 22.04. |
| **PDFolio-Android-preview.apk** | Android 8.0 or later. A preview build. |

The Mac app is ad hoc signed and not notarised. Windows binaries are unsigned. SHA256SUMS.txt contains checksums for the named downloads. PDFolio-source.zip contains the source and licences. The [Android preview](https://github.com/daverage/PDFolio/blob/main/android/README.md) does not include office conversion or accessibility tools.

Keep your original documents. To resume a saved project, add the same original files and open the .folio file from More. Review redactions and document health results manually. The optional veraPDF and pyHanko tools are not included.

[User guide](https://github.com/daverage/PDFolio/blob/v0.10.1/docs/GUIDE.md) · [Issues](https://github.com/daverage/PDFolio/issues)
