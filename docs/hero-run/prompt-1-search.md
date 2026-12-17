Add a search endpoint to this FastAPI books API.

`GET /books/search` with optional query parameters:
- `author`: case-insensitive substring match on the author
- `min_year` and `max_year`: inclusive bounds on `publication_year`
- `genre`: exact genre value (e.g. "Fantasy")

Return the matching books as a JSON list sorted by `publication_year`, then `id`.
Return HTTP 400 if `min_year` is greater than `max_year`.
Make sure the route is not shadowed by `/books/{book_id}`.

Add tests for the new endpoint in tests/test_books.py and make sure the whole suite passes
(`python -m pytest`).
