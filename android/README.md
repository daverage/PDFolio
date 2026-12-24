# PDFolio for Android

**0.1 preview · Android 8.0 or later.** A native, offline companion to the desktop app. Free under the same [GNU AGPL v3](../LICENSE) licence. No account, network permission or broad storage permission.

## Try it

[Download the APK](https://github.com/daverage/PDFolio/releases/latest/download/PDFolio-Android-preview.apk) from the latest release and open it on your Android device. Use a build you trust. If you have a preview older than 0.8.0, save your work and uninstall it first: it was signed with a temporary key.

**Updates:** the app checks GitHub once a day and asks before downloading. The download must match the release checksum, and Android asks you to confirm the install (the first time, it also asks you to allow installs from PDFolio). Choose **Check for updates** in **⋮**, or turn the daily check off in **About PDFolio**.

1. **Choose PDFs**, **Choose photos** or **Scan with camera**. You can also share a PDF or photos to PDFolio from another app. Use **+ Add** and **Scan** to add more. After taking a photo, drag the four corners to the edges of the paper and PDFolio straightens it. Password-protected PDFs ask for their password.
2. Tap thumbnails to select pages. Hold and drag to the gap between pages, or use **Earlier** and **Later**. **Rotate** turns selected pages clockwise. **Remove** changes the arrangement only. **Undo** restores up to 20 recent changes.
3. Tap the app icon or press Back to reach the start screen. Your pages are kept, and you can return to them or start a new PDF.
4. Open **⋮** to split, sign the selected page, duplicate pages, insert a blank page or start over.
5. **Preview** opens the first selected page or the first page of the document.
6. **Save PDF** creates a copy. Choose all pages or a selection, name it, and optionally make it smaller or set a password. Enable **Share after saving** to send it to another app.

**Split** can start a new file before each selected page, every N pages or at every page. Choose a folder and the files are numbered for you.

Your arrangement is kept when you close the app. PDFolio holds working copies, including unlocked copies of protected PDFs, in its private storage until you choose **Start over** (they are cleared the next time the app starts) or uninstall it.

**Sign** places a picture of your handwritten signature on a page. It is not a certificate-based digital signature.

## Scope and privacy

The app organises pages. Page content and drawing resources are copied directly, so searchable pages retain their text. Comments, links, bookmarks and accessibility tags are not kept, and PDF forms are not supported. **Smaller file** re-encodes large pictures at lower quality. Photo and scan pages are downsampled for phone memory. It does not perform OCR, office conversion, redaction or accessibility repairs. Nothing is uploaded; scanning uses your phone's camera app and the network is used only for updates.

## Build

Open this directory in Android Studio, or use OpenJDK 17, Gradle 8.9 and Android SDK 35. Set ANDROID_HOME to the SDK directory. From this directory run

```sh
gradle :app:testDebugUnitTest :app:assembleDebug
```

The signed development APK is in `app/build/outputs/apk/debug/app-debug.apk`. The [workflow](../.github/workflows/android.yml) also exercises launch, photo conversion, rotation and rendering in an Android emulator.

The interface uses Android framework views and the system document picker. Rendering uses Android PdfRenderer. Page copying uses [PdfBox-Android](https://github.com/TomRoush/PdfBox-Android) by Tom Roush, based on Apache PDFBox. [Apache licence](app/src/main/assets/PDFBox-LICENSE.txt), [notices](app/src/main/assets/PDFBox-NOTICE.txt) and the [Bouncy Castle licence](app/src/main/assets/BouncyCastle-LICENSE.txt) are included in the app. The launcher uses PDFolio’s own icon.
