
from app.db.postgres import SessionLocal
from app.db.models import User
from app.rag.retreiver import retrieve_chunks


db = SessionLocal()

try:
    test_emails = [
        "admin@gmail.com",
        "employee@acme.com",
    ]

    query = "What is the employee leave policy?"

    for email in test_emails:
        user = db.query(User).filter(User.email == email).first()

        if not user:
            print(f"\nUser not found: {email}")
            continue

        print(f"\n{'=' * 50}")
        print(f"User: {user.email}")
        print(f"Roles: {[role.name for role in user.roles]}")

        results = retrieve_chunks(
            query=query,
            user=user,
            db=db,
            limit=5,
        )

        print(f"Retrieved chunks: {len(results)}")

        for result in results:
            print(f"\nTitle: {result['title']}")
            print(f"Score: {result['score']:.4f}")
            print(f"Text: {result['text'][:200]}...")

finally:
    db.close()
