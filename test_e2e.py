
import json
import urllib.request
import urllib.parse
import urllib.error
import getpass
import uuid

BASE_URL = "http://127.0.0.1:7000"

print("=== Agentic RAG End-to-End Test ===")

email = input("Admin email: ").strip()
password = getpass.getpass("Admin password: ")

passed = 0
failed = 0


def report(name, success, details=""):
    global passed, failed

    print(f"\n{name}: {'PASS' if success else 'FAIL'}")

    if details:
        print(details)

    if success:
        passed += 1
    else:
        failed += 1


# --------------------------------------------------
# 1. LOGIN
# --------------------------------------------------

login_data = urllib.parse.urlencode({
    "username": email,
    "password": password,
}).encode()

login_request = urllib.request.Request(
    f"{BASE_URL}/api/v1/auth/login",
    data=login_data,
    headers={
        "Content-Type": "application/x-www-form-urlencoded"
    },
)

try:
    with urllib.request.urlopen(login_request, timeout=30) as response:
        token_data = json.loads(response.read())

    token = token_data["access_token"]

    report("Login", bool(token))

except Exception as e:
    report("Login", False, str(e))
    raise SystemExit("Login failed. Cannot continue.")


headers = {
    "Authorization": f"Bearer {token}"
}


# --------------------------------------------------
# 2. UPLOAD AND INDEX DOCUMENT
# --------------------------------------------------

test_id = uuid.uuid4().hex[:8]

title = f"E2E Test Policy {test_id}"

document_content = f"""
Company Leave Policy - End-to-End Test

Annual Leave:
Employees receive 20 working days of annual leave per leave year.

Personal Leave:
Employees may request up to 3 working days of personal leave
per leave year.

Test identifier: {test_id}
""".strip()

filename = f"e2e_test_{test_id}.txt"

boundary = "----WebKitFormBoundary" + uuid.uuid4().hex

body = bytearray()


def add_form_field(name, value):
    body.extend(f"--{boundary}\r\n".encode())
    body.extend(
        f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
    )
    body.extend(str(value).encode())
    body.extend(b"\r\n")


add_form_field("title", title)
add_form_field("department", "HR")
add_form_field("allowed_roles", "admin,manager,employee")

body.extend(f"--{boundary}\r\n".encode())
body.extend(
    f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode()
)
body.extend(b"Content-Type: text/plain\r\n\r\n")
body.extend(document_content.encode())
body.extend(b"\r\n")
body.extend(f"--{boundary}--\r\n".encode())

upload_request = urllib.request.Request(
    f"{BASE_URL}/api/v1/documents/upload",
    data=bytes(body),
    headers={
        **headers,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    },
    method="POST",
)

document_id = None

try:
    with urllib.request.urlopen(upload_request, timeout=90) as response:
        upload_result = json.loads(response.read())

    document_id = upload_result.get("document_id")

    upload_ok = (
        upload_result.get("status") == "completed"
        and upload_result.get("chunks_created", 0) > 0
        and document_id is not None
    )

    report(
        "Document upload and indexing",
        upload_ok,
        json.dumps(upload_result, indent=2),
    )

except Exception as e:
    report("Document upload and indexing", False, str(e))
    raise SystemExit("Upload failed. Cannot continue.")


# --------------------------------------------------
# 3. ASK QUESTION USING THE UPLOADED DOCUMENT
# --------------------------------------------------

question = "How many working days of annual leave are provided?"

chat_request = urllib.request.Request(
    f"{BASE_URL}/api/v1/chat/ask",
    data=json.dumps({
        "question": question
    }).encode(),
    headers={
        **headers,
        "Content-Type": "application/json",
    },
    method="POST",
)

try:
    with urllib.request.urlopen(chat_request, timeout=120) as response:
        chat_result = json.loads(response.read())

    answer = chat_result.get("answer", "")
    sources = chat_result.get("sources", [])

    source_titles = [
        source.get("title", "")
        for source in sources
    ]

    chat_ok = (
        "20" in answer
        and title in source_titles
    )

    report(
        "Agentic RAG answer and source verification",
        chat_ok,
        f"Answer: {answer}\nSources: {source_titles}",
    )

except Exception as e:
    report("Agentic RAG answer", False, str(e))


# --------------------------------------------------
# 4. INVALID TOKEN CHECK
# --------------------------------------------------

invalid_request = urllib.request.Request(
    f"{BASE_URL}/api/v1/chat/ask",
    data=json.dumps({
        "question": "What is the annual leave policy?"
    }).encode(),
    headers={
        "Authorization": "Bearer invalid-token",
        "Content-Type": "application/json",
    },
    method="POST",
)

try:
    urllib.request.urlopen(invalid_request, timeout=30)

    report(
        "Invalid token rejection",
        False,
        "Request unexpectedly succeeded",
    )

except urllib.error.HTTPError as e:
    report(
        "Invalid token rejection",
        e.code == 401,
        f"HTTP status: {e.code}",
    )

except Exception as e:
    report("Invalid token rejection", False, str(e))


# --------------------------------------------------
# SUMMARY
# --------------------------------------------------

print("\n" + "=" * 60)
print(f"E2E SUMMARY: {passed} PASS | {failed} FAIL")
print("=" * 60)

if failed:
    raise SystemExit(1)
