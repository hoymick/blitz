Add a `GET /books/stats` endpoint to this FastAPI books API. It returns JSON with:
- `count`: number of books
- `by_genre`: number of books per genre value (only genres that have books)
- `oldest_year` and `newest_year`: min and max `publication_year`
- `average_year`: mean publication year rounded to 1 decimal
- `span_years`: newest_year - oldest_year

If there are no books, return HTTP 404 with detail "No books". Make sure the route isn't shadowed
by `/books/{book_id}`. Add a test for it.
