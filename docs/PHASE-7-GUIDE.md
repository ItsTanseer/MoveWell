# Week 7 — private provider replies

This is an older optional workflow for storing quote documents. The current main flow is [find and book moving services](BOOKING-GUIDE.md); it does not require replies or Gmail. These older records remain available through their existing URLs for anyone who used them previously.

For example, if a mover emails you `We can move you on Tuesday for ₹12,000`, open that email, copy its text, then choose **Pasted email text** in the app and paste it. If they attach a PDF, download the PDF from Gmail and upload it here instead. If they send a photo or screenshot of the quote, upload it as an image. You do not need to type hundreds of rows or build a dataset.

Attach a provider reply to your move as a PDF, image, or pasted email text.

1. Open your move and click **Provider replies**.
2. Click **Add reply** and choose the provider. Optionally link the reply to a saved quote request for that provider.
3. Choose **PDF**, **Image**, or **Pasted email text**.
4. For PDF/image, choose a file (maximum 10 MB). For pasted text, paste the email body into the text box. Click **Save reply**.
5. Open **Read saved text**. PDFs with selectable text are extracted by PyMuPDF. Images and scanned PDFs are retained but have no OCR in week 7; paste important text as a separate reply if needed.
6. Use **Download original** to retrieve an uploaded file. It is served only after account and move ownership checks.

PDFs are limited to 50 pages. Supported images are PNG, JPEG and WebP. Originals are stored in `private_media/` inside the project, ignored by Git and not exposed through Django static files. Back up that folder together with PostgreSQL if you move computers. The database stores extracted text and the path to the original.

This phase stores and extracts text; automatic quote-field extraction and comparison are planned for week 8. Check extracted text yourself before using it.
