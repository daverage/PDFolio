# PDFolio for Android

**Preview · Android 8.0 or later.** A native, offline companion to the desktop app. Free under the same [GNU AGPL v3](../LICENSE) licence. No account or broad storage permission.

## Try it

[Download the APK](https://github.com/daverage/PDFolio/releases/latest/download/PDFolio-Android-preview.apk) from the latest release and open it on your Android device. Use a build you trust. If you have a preview older than 0.9.0, save your work and uninstall it first: it was signed with a temporary key.

**Updates:** the app checks GitHub once a day and asks before downloading. The download must match the release checksum, and Android asks you to confirm the install (the first time, it also asks you to allow installs from PDFolio). Choose **Check for updates** in **⋮**, or turn the daily check off in **About PDFolio**.

The start screen groups the tools by task. Choose one and PDFolio asks for the file it needs, or choose **Open PDFs or photos** first. You can also share a PDF or photos to PDFolio from another app. While editing, the same tools are under **Tools**.

| Group | Tools |
| --- | --- |
| **Scan** | **Camera scan** (drag the corners to straighten the page), **Photos to PDF**, **Clean up scan** (remove shadows, boost contrast, black and white, with a preview), **Make searchable** (text recognition; English is built in and 26 other languages can be downloaded) |
| **Organise** | **Combine PDFs**, **Split** (before selected pages, every N pages or each page), **Reorder pages**, **Fronts + backs** (alternate two one-sided scans) |
| **Protect** | **Sign** (a picture of your handwriting), **Redact** (black out parts of a page), **Password** (add one, or save without it) |
| **Save & share** | **Smaller file**, **PDF to images** (one JPEG per page), **Get text** (copy, share or save), **Get pictures** |

Tap thumbnails to select pages; page tools then apply only to those. Hold and drag to reorder, or use **Earlier** and **Later**. **Rotate**, **Remove** and **Undo** (20 steps) work on the arrangement. **⋮** duplicates pages, inserts a blank page or starts over. **Save PDF** creates a new copy.

**Redact** and **Clean up scan** turn the affected pages into pictures. Redaction removes what was under the boxes from that page; duplicates of the page and your original file still contain it, and Undo can bring it back until you close the arrangement. Run **Make searchable** afterwards if you need text.

Your arrangement is kept when you close the app. PDFolio holds working copies, including unlocked copies of protected PDFs, in its private storage until you choose **Start over** (they are cleared the next time the app starts) or uninstall it.

**Sign** is not a certificate-based digital signature.

## Share files to PDFolio

Share a PDF, image, text file or a piece of selected text to PDFolio and it arrives as pages. A shared Word document can't be converted faithfully by PDFolio, so it offers to open it in another app for you to print to PDFolio. Excel and PowerPoint files are not accepted; print those from their own apps.

## Print to PDFolio

Choose **⋮ → Print to PDFolio** and switch PDFolio on in Android's printing settings. Then use **Print** in any app, pick **PDFolio** and tap the notification. The page keeps that app's layout. The printed file stays on the device.

## Scope and privacy

The app organises pages. Page content and drawing resources are copied directly, so searchable pages retain their text. Comments, links, bookmarks and accessibility tags are not kept, and PDF forms are not supported. **Smaller file** re-encodes large pictures at lower quality. Photo and scan pages are downsampled for phone memory. Text recognition makes mistakes, so check anything important. There is no office conversion or accessibility repair. Nothing is uploaded; scanning uses your phone's camera app. The network is used only for updates and for recognition languages you choose to download from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast); each is checked against a pinned SHA-256.

## Build

Open this directory in Android Studio, or use OpenJDK 17, Gradle 8.9 and Android SDK 35. Set ANDROID_HOME to the SDK directory. From this directory run

```sh
gradle :app:testDebugUnitTest :app:assembleDebug
```

The build downloads the English recognition data once and checks its SHA-256. The signed development APK is in `app/build/outputs/apk/debug/app-debug.apk`. The [workflow](../.github/workflows/android.yml) also exercises launch, photo conversion, rotation and rendering in an Android emulator.

The interface uses Android framework views and the system document picker. Rendering uses Android PdfRenderer. Page copying uses [PdfBox-Android](https://github.com/TomRoush/PdfBox-Android) by Tom Roush, based on Apache PDFBox. [Apache licence](app/src/main/assets/PDFBox-LICENSE.txt), [notices](app/src/main/assets/PDFBox-NOTICE.txt) and the [Bouncy Castle licence](app/src/main/assets/BouncyCastle-LICENSE.txt) are included in the app. Text recognition uses [Tesseract4Android](https://github.com/adaptech-cz/Tesseract4Android); see its [notices](app/src/main/assets/OCR-NOTICE.txt). The launcher uses PDFolio’s own icon.
