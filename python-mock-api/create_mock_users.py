#!/usr/bin/env python3
"""
Script to create mock users in Keycloak using the Admin REST API.
Creates NUM_USERS users in the Formos realm with deterministic names
(must stay in sync with TMS seed_keycloak_mock_employees.sql).
"""

import requests
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Optional, Tuple

# Configuration (local Keycloak docker-compose: host 8180 -> container 8080)
KEYCLOAK_URL = "http://localhost:8180"
ADMIN_REALM = "master"  # Admin authentication must use 'master' realm
TARGET_REALM = "Formos"  # Realm where users will be created
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin"
ADMIN_CLIENT_ID = "admin-cli"  # Default Keycloak admin client (public client)
ADMIN_CLIENT_SECRET = None  # Set if using a confidential client
NUM_USERS = 10
BATCH_SIZE = 10  # Number of concurrent requests
DEFAULT_PASSWORD = "Password123!"

# index 1..10 → (firstName, lastName). Keep identical to TMS SQL seed.
FIXED_USERS: Dict[int, Tuple[str, str]] = {
    1: ("Ashley", "Warren"),
    2: ("Amanda", "Hurst"),
    3: ("Dylan", "Ortiz"),
    4: ("Amanda", "Young"),
    5: ("Julia", "Reed"),
    6: ("Frank", "Green"),
    7: ("Frank", "Wilson"),
    8: ("Wayne", "Montgomery"),
    9: ("Donald", "Briggs"),
    10: ("Bobby", "Dunn"),
}


def get_admin_token(keycloak_url: str, realm: str, username: str, password: str, client_id: str, client_secret: Optional[str] = None) -> Optional[str]:
    """Get admin access token from Keycloak."""
    token_url = f"{keycloak_url}/realms/{realm}/protocol/openid-connect/token"
    
    data = {
        "grant_type": "password",
        "client_id": client_id,
        "username": username,
        "password": password
    }
    
    # Add client secret if provided (for confidential clients)
    if client_secret:
        data["client_secret"] = client_secret
    
    try:
        response = requests.post(token_url, data=data, timeout=10)
        
        if response.status_code == 200:
            return response.json()["access_token"]
        else:
            # Better error reporting
            error_detail = response.text
            try:
                error_json = response.json()
                error_detail = error_json.get("error_description", error_json.get("error", error_detail))
            except:
                pass
            print(f"Authentication failed (HTTP {response.status_code}): {error_detail}")
            print(f"\nTroubleshooting tips:")
            print(f"  1. Verify admin credentials: username='{username}', password is correct")
            print(f"  2. Check if client '{client_id}' exists in realm '{realm}'")
            print(f"  3. Ensure client '{client_id}' has 'Direct Access Grants' enabled")
            if not client_secret:
                print(f"  4. If using a confidential client, set ADMIN_CLIENT_SECRET")
            return None
    except requests.exceptions.RequestException as e:
        print(f"Connection error: {e}")
        print(f"Make sure Keycloak is running at {keycloak_url}")
        return None
    except Exception as e:
        print(f"Unexpected error: {e}")
        return None


def create_user(keycloak_url: str, realm: str, token: str, user_data: Dict) -> tuple:
    """Create a single user in Keycloak."""
    users_url = f"{keycloak_url}/admin/realms/{realm}/users"
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(users_url, headers=headers, json=user_data, timeout=10)
        
        if response.status_code == 201:
            return (True, user_data["username"], None)
        elif response.status_code == 409:
            return (False, user_data["username"], "User already exists")
        else:
            return (False, user_data["username"], f"HTTP {response.status_code}: {response.text}")
    except Exception as e:
        return (False, user_data["username"], str(e))


def generate_user_data(index: int) -> Dict:
    """Generate mock user data (deterministic; matches TMS SQL seed)."""
    first_name, last_name = FIXED_USERS[index]
    username = f"user{index:04d}"  # user0001, user0002, etc.
    email = f"{username}@example.com"
    departments = ["Engineering", "Sales", "Marketing", "HR", "Finance", "Operations"]

    return {
        "username": username,
        "email": email,
        "firstName": first_name,
        "lastName": last_name,
        "enabled": True,
        "emailVerified": True,
        "credentials": [{
            "type": "password",
            "value": DEFAULT_PASSWORD,
            "temporary": False
        }],
        "attributes": {
            "employeeId": [f"{index:03d}"],  # TMS employee_code 001…010
            "department": [departments[(index - 1) % len(departments)]]
        }
    }


def main():
    """Main function to create users."""
    print(f"Connecting to Keycloak at {KEYCLOAK_URL}...")
    print(f"Authenticating in realm: {ADMIN_REALM}")
    print(f"Creating users in realm: {TARGET_REALM}")
    print(f"Creating {NUM_USERS} users...")
    print("-" * 60)
    
    # Get admin token (must authenticate in 'master' realm)
    token = get_admin_token(KEYCLOAK_URL, ADMIN_REALM, ADMIN_USERNAME, ADMIN_PASSWORD, ADMIN_CLIENT_ID, ADMIN_CLIENT_SECRET)
    if not token:
        print(f"\nFailed to get admin token.")
        print(f"Note: Admin authentication must use the '{ADMIN_REALM}' realm.")
        return
    
    print("✓ Admin token obtained")
    print(f"Starting user creation with {BATCH_SIZE} concurrent requests...")
    print("-" * 60)
    
    # Create users in batches
    success_count = 0
    error_count = 0
    start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=BATCH_SIZE) as executor:
        # Submit all tasks
        futures = {
            executor.submit(create_user, KEYCLOAK_URL, TARGET_REALM, token, generate_user_data(i)): i
            for i in range(1, NUM_USERS + 1)
        }
        
        # Process completed tasks
        for future in as_completed(futures):
            success, username, error = future.result()
            if success:
                success_count += 1
                print(f"✓ Created {username}")
            else:
                error_count += 1
                print(f"✗ Failed to create {username}: {error}")
    
    elapsed_time = time.time() - start_time
    
    print("-" * 60)
    print(f"✓ Successfully created: {success_count} users")
    print(f"✗ Failed: {error_count} users")
    print(f"⏱  Total time: {elapsed_time:.2f} seconds")
    if elapsed_time > 0:
        print(f"📊 Average: {success_count / elapsed_time:.2f} users/second")
    print("-" * 60)
    print(f"\nDefault password for all users: {DEFAULT_PASSWORD}")
    print(f"Realm: {TARGET_REALM}")
    print(f"Access Keycloak at: {KEYCLOAK_URL}")
    print(f"Users: user0001 … user{NUM_USERS:04d}")


if __name__ == "__main__":
    main()
