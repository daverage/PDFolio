# Building editable documents from PDFs

**The goal is to edit the result comfortably.** Typing into a paragraph should move the following text. Adding a table row should move the content below it. For a visual facsimile, use **Export PDF**. For instructions see [Convert and extract](GUIDE.md#convert-and-extract).

## What the research changed

[Microsoft’s explanation of PDF conversion](https://support.microsoft.com/en-gb/word/opening-pdfs-in-word?ver=15) describes why rebuilding a document requires inference. Coordinates can survive even when the relationships between words, rows and columns are lost. A converter can approximate the appearance by anchoring text all over a page, but that makes ordinary editing difficult.

| Approach | Benefit | Trade-off and decision |
| --- | --- | --- |
| Reproduce page coordinates in Word | Preserves fixed positioning | Moving a sentence can require moving many objects. PDFolio generates no text boxes, floating drawings or page-sized text frames. |
| Reconstruct paragraphs and tables | Ordinary edits reflow naturally | Fonts, page breaks and spacing can change. This is PDFolio’s default. |
| Use a document understanding model | A project such as [Docling](https://github.com/docling-project/docling) can analyse complex layouts and tables | Model distribution, startup and testing add complexity. The initial implementation reuses local text and image analysis, with optional English OCR. |

## How the tools work

- **Word** uses [PyMuPDF text geometry](https://pymupdf.readthedocs.io/en/latest/recipes-text.html) to group nearby lines of similar size and order simple columns. It estimates heading levels by size and weight. [python-docx](https://python-docx.readthedocs.io/en/latest/user/quickstart.html) writes standard paragraph styles, bullet lists, editable tables and optional inline pictures. Table text is excluded from the surrounding paragraphs. Complex lists, floating captions and nested columns may need correction.
- **Excel** first looks for ruled cells. A second pass checks for repeating column positions across consecutive lines. In a sample, splitting on aligned words alone turned “Station name” into two cells. Checking segment spacing preserved the header. **Aligned columns** relaxes the row threshold for short or text-only tables. Each table gets a separate sheet so unrelated data stays separate. [XlsxWriter](https://xlsxwriter.readthedocs.io/introduction.html) writes numbers or explicit strings. Formula-like text remains literal. Review decimal conventions, account numbers, merged cells and tables split across pages.
- **OCR** runs on a temporary rendering of a textless page. Thin grid lines are separated before recognition and restored for cell detection. This improved the five-row scanned test fixture. Scans still need proofreading, especially for numbers, punctuation and small text.
- **Text and images** offer direct alternatives when the intended result is a quotation or a picture. Text can keep PDF line breaks. [Embedded raster images](https://pymupdf.readthedocs.io/en/latest/recipes-images.html) can include transparency masks and hidden portions outside a visible crop. Image extraction preserves JPEG or PNG where possible and reconstructs supported transparency as PNG.
- **Navigation** takes inspiration from the separate task choices in [PDFsam Basic](https://pdfsam.org/pdfsam-basic/). Four start-screen shortcuts lead to one shared page selector and preview. Once a file is open, the toolbar has a single **Convert & extract** entry. **Extract pages** still creates a PDF.

## What was tested

Run `python -m unittest -v tests.test_conversion`. The fixtures cover grids, aligned columns, two-column text, scans, duplicate images, transparency and selected pages. Tests reopen DOCX files and inspect their XML for forbidden positioning elements. Workbook checks inspect cell types and verify formula-like source values produce no formulas. These are focused regression examples. They do not establish an accuracy rate on arbitrary PDFs.

The desktop tools are free and run locally. The [project licence](../LICENSE) and [dependency notices](../README.md#licence-and-acknowledgements) apply to the source and packaged applications.
