import sys
import os
import time
import json
import urllib.request
import urllib.parse
import urllib.error

# Add parent dir to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.database.actions as db
from src.database.connection import get_connection

BASE_URL = "http://localhost:5000/api"

def make_request(method, url, data=None, headers=None, files=None):
    if headers is None: headers = {}
    
    req = urllib.request.Request(url, method=method)
    for k, v in headers.items():
        req.add_header(k, v)
        
    if files:
        # Multipart encoding manually
        boundary = 'wL36Yn8afVp8Ag7AmP8qZ0Sa4nczIg'
        req.add_header('Content-Type', f'multipart/form-data; boundary={boundary}')
        
        body = []
        # Add fields
        if data:
            for k, v in data.items():
                body.append(f'--{boundary}'.encode())
                body.append(f'Content-Disposition: form-data; name="{k}"'.encode())
                body.append(b'')
                body.append(str(v).encode())
        
        # Add files
        for key, (filename, content, mime) in files.items():
            body.append(f'--{boundary}'.encode())
            body.append(f'Content-Disposition: form-data; name="{key}"; filename="{filename}"'.encode())
            body.append(f'Content-Type: {mime}'.encode())
            body.append(b'')
            body.append(content.encode())
            
        body.append(f'--{boundary}--'.encode())
        body.append(b'')
        req.data = b'\r\n'.join(body)
        
    elif data:
        if headers.get('Content-Type') == 'application/json':
            req.data = json.dumps(data).encode('utf-8')
        else:
            req.data = urllib.parse.urlencode(data).encode('utf-8') # Default form

    try:
        with urllib.request.urlopen(req) as response:
            return response.status, response.read().decode('utf-8')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8')
    except Exception as e:
        return 0, str(e)


def test_full_flow():
    print("🚀 Starting E2E Test (urllib)...")

    # 1. SETUP
    print("\n[1] Setting up Test Tenant...")
    timestamp = int(time.time())
    admin_email = f"test_admin_{timestamp}@test.com"
    admin_password = "password123"
    
    res = db.create_client_with_admin(
        name=f"Test Corp {timestamp}",
        admin_email=admin_email,
        admin_password=admin_password,
        plan_tier="pro",
        domain_prefix=f"test{timestamp}"
    )
    if not res["success"]:
        print(f"❌ Failed to create client: {res}")
        return
    client_id = res["client_id"]
    print(f"✅ Client Created: {client_id}")

    # 2. AUTH
    print("\n[2] Logging in...")
    # Fix import error if any by ensuring json headers
    status, body = make_request("POST", f"{BASE_URL}/login", 
                                data={"email": admin_email, "password": admin_password},
                                headers={"Content-Type": "application/json"})
    
    if status != 200:
        print(f"❌ Login Failed: {body}")
        return
    print(f"DEBUG LOGIN BODY: {body}")
    token = json.loads(body)["token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("✅ Login Successful")

    # 3. SCOPE
    print("\n[3] Creating Department 'Engineering'...")
    status, body = make_request("POST", f"{BASE_URL}/admin/departments",
                                data={"name": "Engineering"},
                                headers={**headers, "Content-Type": "application/json"})
    if status != 200:
        print(f"❌ Create Dept Failed: {body}")
        return
    dept_id = json.loads(body)["id"]
    print(f"✅ Department Created: {dept_id}")

    # 4. UPLOAD
    print("\n[4] Uploading File mocked as Engineering...")
    files = {'file': ('test_spec.txt', 'CONFIDENTIAL ENGINEERING DOCUMENT FOR PROJECT X. THIS IS SECRET.', 'text/plain')}
    status, body = make_request("POST", f"{BASE_URL}/upload", 
                                data={'department_id': dept_id},
                                files=files, headers=headers)
    if status != 200:
        print(f"❌ Upload Failed: {body}")
        return
    doc_id = json.loads(body)["doc_id"]
    print(f"✅ Upload Successful: {doc_id}")

    # 5. RETRIEVAL
    print("\n[5] Waiting 5s for indexing...")
    time.sleep(5)
    
    # Session
    status, body = make_request("POST", f"{BASE_URL}/sessions", 
                                data={"title": "E2E Test Session"}, # Add title required by schema?
                                headers={**headers, "Content-Type": "application/json"})
    
    if status != 200:
        print(f"❌ Session Create Failed: {body}")
        return
        
    session_id = json.loads(body)["id"]
    
    # Query
    query = "What project is this document about?"
    print(f"   Querying: '{query}'")
    
    status, body = make_request("POST", f"{BASE_URL}/query",
                                data={"query": query, "session_id": session_id, "mode": "rag"},
                                headers={**headers, "Content-Type": "application/json"})
    
    if status != 200:
        print(f"❌ Query Failed: {body}")
    else:
        print("✅ Query Request Accepted.")
        # Check if response contains our keywords
        if "Project X" in body or "Engineering" in body:
             print("   ✅ MATCH FOUND in Stream!")
        else:
             print("   ⚠️  Response received but verification unsure (SSE Format).")
             # print(body[:200]) # Debug

    print("\n✨ E2E Flow Finished!")

if __name__ == "__main__":
    test_full_flow()
