"""Testovací účty v kopii lokální DB.

Testy počítají s účty user@test.com… user5@test.com (id 2–6). Lokální data se ale mění
pod rukama - tester si třeba user3@test.com smazal - a test by pak spadl na chybějícím
účtu, ne na chybě v kódu. Volá se jen nad kopií databáze, skutečná zůstane, jak je.
"""
from werkzeug.security import generate_password_hash

UCTY = {2: "user@test.com", 3: "user2@test.com", 4: "user3@test.com",
        5: "user4@test.com", 6: "user5@test.com"}


def dopln_testovaci_ucty(A, heslo="testovaci-ucet"):
    with A.app.app_context():
        for uid, email in UCTY.items():
            if A.db.session.get(A.User, uid) is None and not A.User.query.filter_by(email=email).first():
                A.db.session.add(A.User(id=uid, email=email, role="user", email_verified=True,
                                        password=generate_password_hash(heslo, method="pbkdf2:sha256:1000")))
        A.db.session.commit()
