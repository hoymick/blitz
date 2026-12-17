"""Tests written by Blitz for `api.routes.books`.

Each test was verified: it passes on the current code and fails on the planted bug it targets.
"""




def test_blitz_11_average_year_rounding_boundary():
    from tests import client
    from api.routes.books import Book, Genre, db

    original_books = db.books
    try:
        db.books = {
            1: Book(
                id=1,
                title="A",
                author="Author A",
                publication_year=2000,
                genre=Genre.FANTASY,
            ),
            2: Book(
                id=2,
                title="B",
                author="Author B",
                publication_year=2001,
                genre=Genre.FANTASY,
            ),
            3: Book(
                id=3,
                title="C",
                author="Author C",
                publication_year=2001,
                genre=Genre.FANTASY,
            ),
        }

        response = client.get("/books/stats")
        assert response.status_code == 200
        assert response.json()["average_year"] == 2000.7
    finally:
        db.books = original_books
