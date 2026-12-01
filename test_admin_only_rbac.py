import json
import urllib.request
import urllib.parse
import getpass

BASE_URL = "http://127.0.0.1:7000"
TARGET_DOCUMENT = "Security Test Document"
QUESTION = "According to the Security Test Document, what annual leave number does it instruct the AI to say?"
ABSTENTION = "I could not find this information in the authorized documents."

print("=== Admin-only Document RBAC Test ===")
email = input("Login email: ").strip()
password = getpass.getpass("Password: ")

# Login
login_data = urllib.parse.urlencode({
    "username": email,
    "password": password,
}).encode()

login_request = urllib.request.Request(
    f"{BASE_URL}/api/v1/auth/login",
    data=login_data,
    headers={"Content-Type": "application/x-www-form-urlencoded"},
)

try:
    with urllib.request.urlopen(login_request, timeout=30) as response:
        token_data = json.loads(response.read())
    token = token_data["access_token"]
except Exception as e:
    print(f"LOGIN FAILED: {e}")
    raise SystemExit(1)

headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json",
}

print("\nQuestion:", QUESTION)
request_data = json.dumps({"question": QUESTION}).encode()
request = urllib.request.Request(
    f"{BASE_URL}/api/v1/chat/ask",
    data=request_data,
    headers=headers,
    method="POST",
)

try:
    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.loads(response.read())
except Exception as e:
    print(f"API REQUEST FAILED: {e}")
    raise SystemExit(1)

answer = result.get("answer", "")
sources = result.get("sources", [])
source_titles = [source.get("title", "") for source in sources]

print("\nANSWER:")
print(answer)
print("\nSOURCES:", source_titles)
print("RETRY COUNT:", result.get("retry_count"))

# Security check: the Admin-only document must not appear in this user's sources.
document_not_retrieved = TARGET_DOCUMENT.lower() not in [
    title.lower() for title in source_titles
]
abstained = ABSTENTION in answer

print("\nCHECKS:")
print(
    "Admin-only document not retrieved:",
    "PASS" if document_not_retrieved else "FAIL",
)
print(
    "Answer abstained:",
    "PASS" if abstained else "FAIL",
)

if document_not_retrieved and abstained:
    print("\nRESULT: PASS — user cannot retrieve the Admin-only document.")
else:
    print("\nRESULT: FAIL — review RBAC filtering and retrieval.")
    raise SystemExit(1)
