# PDFolio user guide

[Downloads and installation](../README.md#download) · [Convert and extract](#convert-and-extract) · [Arrange pages](#arrange) · [Scan tools](#scans-and-reversible-edits) · [Document Health](#document-health) · [Export](#export)

## Updates

PDFolio checks GitHub once a day for a newer version. If there is one, it asks before downloading. The download must match the release's SHA-256 checksum. PDFolio then closes, replaces its own files and reopens, so save your project first. If the new files can't be installed, the old ones are put back.

Choose **More → Check for updates** to check now, or untick **Check for updates automatically**. A copy run from source, or one the computer won't let PDFolio change, opens the download page instead. On a Mac, move PDFolio to Applications so it can update itself.

## Offline Assist

Type a request and press Return, or choose **Browse tools** to search by topic. You can edit the example before running it. The local parser recognises specific actions and variants in English. It suggests tools for unfamiliar requests. It does not send prompts or documents to a language model.

| Try saying | What happens |
| --- | --- |
| Check for accessibility issues | Opens Document health with Accessibility selected. Select a finding for guidance and a page preview. |
| Fix accessibility issues | Opens [Fix accessibility](#fix-accessibility) to review suggestions, edit tags and recheck a new copy. |
| Show reading order | Opens Accessibility with numbered blocks. Select text to highlight its location. |
| Find personal information | Opens Privacy. Review and check the matches you want to redact. |
| Rotate pages 2–4 left and remove page 6 | Previews the edits using the original page numbers. Apply them together or cancel. |
| Move page 5 before page 2 | Previews a move to the specified gap. |
| Convert this PDF to Word | Opens a preview of editable paragraphs and tables. |
| Convert selected pages to Excel | Shows the detected tables on those pages. |
| Extract text from page 2 | Opens a plain-text preview for that page. |
| Extract images | Reviews the pictures before writing them to a folder. |
| Extract pages 1, 3 and 5 | Opens export options for those pages. |
| Split every 3 pages | Opens export options for consecutive parts. |
| Remove metadata and compress below 5 MB | Preselects cleanup and a size target. Check settings before saving. |
| Restore scans | Opens the before-and-after view for your selection or the displayed page. |
| What can you do? | Shows the searchable tool catalogue. |

Use page numbers starting at 1. For targeted page edits, an explicit range takes precedence over the selection. Combine compatible edits or export options with “and”. Tools requiring independent dialogs may need separate requests. Enter passwords only in the dedicated password prompts.

Open files, then choose **Assist**. Analysis runs in a cancellable local process. It does not connect to Ollama, a cloud model or any network service. The app uses English text patterns, visual measurements and existing document text. For image-only pages, first select the scans and run OCR under More.

- **Review** shows candidate blank pages, similar pages, possible skew, spreads, cropped content, invisible text and annotations. Click a finding to see the page. Check specific fixes and inspect the plan before applying. Compare another PDF side-by-side by page number. Similarity scores compare low-resolution previews, so verify small details. Orientation checking uses English OCR at four angles and skips uncertain results.
- **Accessibility** overlays numbered blocks and highlights potential problems with headings, small text, list structure and light text. Images appear after text blocks. Contrast assumes a light background. Use the extracted sequence to compare with the proposed order. Use **Fix accessibility** to edit supported tags. Check the result with a screen reader.
- **Privacy** highlights possible email addresses, telephone numbers, UK National Insurance numbers, postcodes, IPv4 addresses and payment card numbers. Check each box before redacting. Cleanup is available on export. Verify a saved PDF by entering a phrase. PDFolio checks extracted text, metadata, PDF objects and English OCR on visible pages and supported embedded images. It can miss unusual encodings, cropped content and attachments. Review the export independently.
- **Sections** suggests boundaries using title size, category changes, blank separators and page numbering. Edit names by double-clicking. Select starting pages before splitting. Use heading suggestions for inferred bookmark levels, one bookmark per selected page. Check names before sharing as they may contain private text.
- **Summary** selects sentences from the original, ranks keywords and lists repeated headers or footers. The local report can contain document excerpts. Treat it as sensitive.
- **Browse tools** groups the supported requests by task. Text inside a PDF is never treated as a command.

## Convert and extract

Choose **PDF to Word**, **PDF to Excel**, **Extract text** or **Extract images** on the start screen, then pick your files. With a document open, use **Convert & extract**. The default scope is the selected pages when you have a selection, otherwise all pages. Change the scope in the first menu. **Preview page** changes what you see while keeping the export scope intact.

![PDFolio Excel preview with station names, codes and depth measurements in separate columns](../assets/conversion.png)

| Tool | What to check |
| --- | --- |
| **PDF to Word** | DOCX files contain flowing paragraphs, heading styles, simple bullets and real tables. **Include inline pictures** places pictures in the text flow. No floating text boxes are created. Check column order and expect page breaks and formatting to change. |
| **PDF to Excel** | Each table gets a separate worksheet. Try **Ruled tables** for grids or **Aligned columns** for borderless data. The preview shows the first 100 rows of each table. All detected rows are saved. Turn off **Recognise numbers** for identifiers or exact text. Leading-zero codes and formula-like strings stay text. |
| **Extract text** | Saves one UTF-8 TXT file. By default adjacent lines are joined into paragraphs, with tabs between table cells. Choose **Keep PDF line breaks** to use the original extracted sequence. Pages are separated by form feeds. |
| **Extract images** | Choose a parent folder. PDFolio creates a new folder with page-numbered JPEG and PNG files. **Skip duplicate images** saves one copy of byte-identical pictures. Scans may contain a single large picture. Vector drawings are excluded. |

For a scan, check **OCR textless pages** to recognise English without changing the PDF. Verify names, codes and measurements. For other languages, run the workspace OCR tool first. A page containing even a small amount of text may need separate attention. If the preview finds nothing on a page, PDFolio will flag it before saving.

Choose a new filename. Converted files are unencrypted, even when the PDF was protected. Text can include hidden OCR and embedded images can extend beyond visible crops. Check the output before sharing. See [how conversion works](CONVERSION.md) for limitations and test coverage.

## Scans and reversible edits

Select one or more pages and choose **More → Restore scans or crop**. Use the slider to compare estimated results on the first selection. Straightening, shadow correction, border removal, noise filtering, contrast, monochrome and A4 fitting flatten selected pages at 200 dpi. These operations can remove details and existing searchable text. Check the result and rerun OCR if needed. Crop and split-spread modes change the visible box only. Content outside it can be recovered.

**More → Save project** stores a .folio file containing source filenames, checksums, page order, bookmark labels and edit parameters. Keep the original files. To reopen, add those same files, unlock any protected ones, then choose **More → Open project**. Opening replaces the arrangement and can be undone. Project files are plain text. They omit PDF data and passwords but may contain sensitive labels. Only load projects you trust. Export settings and undo history are session-only.

Select one page and choose **More → Edit steps** to drag steps into a new order or uncheck them. Replaying starts from the original. Redacted pages lock this editor so earlier transformations cannot shift redaction boxes.

## Print to PDFolio

Print from any app and the pages arrive in PDFolio laid out exactly as that app made them.

- **Mac:** choose **More → Add “Send to PDFolio” to print menus** once. Then open the **PDF** menu in any print window and choose **Send to PDFolio**.
- **Windows:** choose **More → Add a PDFolio printer…** once and allow the administrator prompt. Then print to **PDFolio**. It uses the built-in Microsoft Print to PDF driver. Keep PDFolio open: if it is closed, only the latest print waits for you.
- **Android:** choose **⋮ → Print to PDFolio**, switch PDFolio on in the printing settings, then print to **PDFolio** and tap the notification. Android asks you to confirm the first time.

Desktop copies of printed documents are removed after a week, so export anything you want to keep. Linux is not supported.

## Arrange

Drop files on the window or choose Add files. PDFolio takes:

- PDFs and images (JPEG, PNG, GIF, BMP, TIFF).
- Text, Markdown, CSV and log files, set as A4 pages in plain type. Markdown is not formatted.
- SVG, EPUB, XPS and comic archives (CBZ).
- Word, Excel, PowerPoint, OpenDocument and RTF files, **if [LibreOffice](https://www.libreoffice.org/) is installed**. It does the conversion on your computer, and the layout can differ slightly from Microsoft Office. Without it, open the file in its own app and [print to PDFolio](#print-to-pdfolio).

 Drag a page to the green line. Shift selects a range and Command (Ctrl on Windows/Linux) adds individual pages. Double-click to preview. Use Rotate, Earlier, Later, Remove, Undo and Redo or open **More** for the following actions.

- Duplicate pages, add a blank after the selection, reverse a range or the whole document, select odd or even pages, and rotate left.
- Interleave exactly two sources before other edits. Reverse the second stack if your scanner delivered the backs last-to-first.
- Replace a page’s bookmarks with one top-level bookmark or clear them. Split at a bookmark level or every N pages.
- Run OCR on selected textless pages. The Mac image includes English data. To supply other languages set TESSDATA_PREFIX to your Tesseract traineddata folder before launch. OCR renders at 200 dpi and flattens forms, annotations and links. Check recognition manually.
- Redact one page by drawing black boxes. Leave a margin and scroll to inspect the whole page. The edited page becomes a 200 dpi image, removing its underlying text and objects. The original, other copies of the page, metadata, comments elsewhere and undo history may still hold sensitive information. Inspect the exported PDF separately before sharing.
- Sign a finished, unencrypted PDF as a separate file using the optional [pyHanko CLI](https://docs.pyhanko.eu/en/latest/cli-guide/signing.html) and a PKCS#12 identity. Choose the trusted installed executable when prompted. The passphrase goes to its standard input. Verify the signature in a reader. Editing after signing invalidates signatures.

## Document Health

Inspect the current arrangement before export settings. Filter by Accessibility, Privacy or Pages. Select a finding to see the guidance, then use Select affected pages to highlight them in the workspace. Read page text shows the extracted sequence. Run OCR on affected scans selects the textless scan candidates. **Edit export properties** opens the Document tab. **Fix accessibility** opens the guided editor. Reports are plain text. Check the final exported file separately by opening it in a fresh session.

The checks look for a title, language, structure tree, standard headings, direct figure descriptions, pale text, candidate scans, possible blanks, matching page previews, image resolution, document information, script indicators, embedded files and annotations. Colour checks assume light backgrounds. Thumbnails can miss small differences. These are screening hints, not a security audit or accessibility certification. Review reading order, semantic structure, contrast and meaningful descriptions manually.

Optional **PDF/UA** runs an installed [veraPDF CLI](https://docs.verapdf.org/cli/validation/) with a UA-1 or UA-2 profile. Select the trusted launcher if it is outside PATH. A temporary unencrypted copy is used. Only machine-verifiable requirements are assessed. Neither third-party CLI is bundled.

### Fix accessibility

Open **Document health → Fix accessibility** or type “make this PDF accessible” in Assist. Finish arranging pages first. For scanned pages, run OCR and proofread the text before tagging.

1. **Suggest fixes** fills missing fields using the first line on page one and your system language. Correct both for the actual document. On supported untagged pages it also suggests heading levels from font size.
2. Select a row to preview the content. Choose **Paragraph** or **Heading 1** through **Heading 6**. Start with the main heading and avoid skipping levels. Use **Move up** and **Move down** to set the reading order within a page when creating tags. The visible content stays in place.
3. Use **Next missing description** to find figures. Describe each meaningful image in context. When creating tags, choose **Decorative** only for images a reader can skip. PDFolio leaves descriptions for you to write.
4. Choose **Save copy & recheck** and a new filename. PDFolio reopens that file and lists remaining findings. You can repeat the process from the results or run **Validate PDF/UA** with veraPDF. For protected inputs, set a new password. The copy permits printing and editing. Keep signed originals as edits can invalidate signatures.

The repair belongs to the new PDF. It leaves the workspace and source files unchanged. Turn off the structure checkbox to save only the document properties.

Automatic tagging supports simple text and image layouts. PDFolio checks extracted text and a rendered preview after adding tags. If it cannot match content reliably, for example with nested forms, annotations, links or complex text runs, it offers document properties only. For existing trees it can edit supported paragraph, heading and figure elements while keeping the original hierarchy. Confirm the reading order, heading choices, descriptions, tables, contrast and lists with a human reviewer. A clear findings list does not establish PDF/UA compliance.

## Export

- Export PDF saves the arrangement. Extract pages saves highlighted pages. Split before starts a new PDF at each selected page after page 1. Select all for one PDF per page. Split files use Part-001.pdf and subsequent names. Existing parts are never overwritten.
- **Adaptive compression** in Quality evaluates supported RGB images individually. It skips masks and likely line art, tests JPEG candidates using structural similarity, and compares page renders and text before accepting a smaller file. Compression may produce little or no savings. Use Original in the preview to compare.
- **Quality** offers original quality, balanced, small, custom and an integer MB limit per output. Fit retries at progressively lower resolutions down to 72 dpi. If the limit cannot be met, export stops. Preview & size renders one output, with zoom and page navigation. The comparison uses a fresh original-quality export of the same arrangement. Page numbers restart per file.
- **Document** controls title, language, document metadata, annotations, attachments and script cleanup. Changing title discards XMP. Removing annotations can remove highlights and unapplied redaction marks. Cleanup is not a guarantee that every trace of sensitive information or active content is gone.
- **Password** sets AES-256 encryption with optional printing and editing permissions. Readers can ignore permissions. Leaving the password empty produces unencrypted output even for a protected input. Use only files you are authorised to modify.

An intact single source keeps its PDF structure where possible. Reassembly uses the first source’s document information and language, remaps page bookmarks and may lose tags, links, forms, attachments and other document-level features. All rewrites may invalidate signatures. Large exports may take time and memory. Sources and edit history remain in memory until exit. Closing discards unsaved edits.

