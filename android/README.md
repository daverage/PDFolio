# PDFolio for Android

**0.1 preview · Android 8.0 or later.** A native, offline companion to the desktop app. Free under the same [GNU AGPL v3](../LICENSE) licence. No account, network permission or broad storage permission.

## Try it

Download the APK artifact from a successful [Android preview build](https://github.com/daverage/PDFolio/actions/workflows/android.yml). GitHub may require sign-in for build artifacts. Unzip the archive and open the APK on your Android device. Use a build you trust. The preview uses development signing. Builds signed with different keys cannot update one another. Save your work before uninstalling an earlier preview.

1. **Choose PDFs** or **Choose photos**. You can also share a PDF or photos to PDFolio from another app. Use **+ Add** to combine files. Photos become individual PDF pages, sized to fit and rotated using their orientation metadata.
2. Tap thumbnails to select pages. Hold and drag to the gap between pages, or use **Earlier** and **Later**. **Rotate** turns selected pages clockwise. **Remove** changes the arrangement only. **Undo** restores up to 20 recent changes.
3. **Preview** opens the first selected page or the first page of the document. Use Previous and Next to review it.
4. **Save PDF** creates a copy using Android’s file picker. Choose all pages to merge, or select a subset to extract it. To split a document, save each selection in turn. Enable **Share after saving** to send the copy to another app.

## Scope and privacy

This first version focuses on page organisation. PDF content and drawing resources are copied directly, so searchable pages retain their text. Photo pages are downsampled for phone memory. The app does not perform OCR, office conversion, signing, redaction or accessibility repairs.

The output is an unencrypted PDF of the arranged page content. Links, comments, bookmarks and document-level tags are omitted. Protected and form PDFs are unsupported. Check the copy before sharing. Removing pages is not secure redaction. The app keeps temporary copies in its private cache and removes them on normal session exit. Older abandoned cache folders are cleared on a later launch. Save before leaving the app as Android may end the session. Your chosen storage provider or share target may sync files independently.

## Build

Open this directory in Android Studio, or use OpenJDK 17, Gradle 8.9 and Android SDK 35. Set ANDROID_HOME to the SDK directory. From this directory run

```sh
gradle :app:testDebugUnitTest :app:assembleDebug
```

The signed development APK is in `app/build/outputs/apk/debug/app-debug.apk`. The [workflow](../.github/workflows/android.yml) also exercises launch, photo conversion, rotation and rendering in an Android emulator.

The interface uses Android framework views and the system document picker. Rendering uses Android PdfRenderer. Page copying uses [PdfBox-Android](https://github.com/TomRoush/PdfBox-Android) by Tom Roush, based on Apache PDFBox. [Apache licence](app/src/main/assets/PDFBox-LICENSE.txt), [notices](app/src/main/assets/PDFBox-NOTICE.txt) and the [Bouncy Castle licence](app/src/main/assets/BouncyCastle-LICENSE.txt) are included in the app. The launcher uses PDFolio’s own icon.
