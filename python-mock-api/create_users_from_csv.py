#!/usr/bin/env python3
"""
Script to create Keycloak users from a CSV file.
Reads users.csv and creates users in Keycloak with their roles.
"""

import requests
import csv
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Optional, List, Tuple
import sys

# Configuration
KEYCLOAK_URL = "http://localhost:8080"
ADMIN_REALM = "master"  # Admin authentication must use 'master' realm
TARGET_REALM = "Formos"  # Realm where users will be created
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "change_me"  # Update based on your docker-compose.yml
ADMIN_CLIENT_ID = "admin-cli"  # Default Keycloak admin client (public client)
ADMIN_CLIENT_SECRET = None  # Set if using a confidential client
CSV_FILE = "users.csv"
DEFAULT_PASSWORD = "Password123!"  # Default password for all users
BATCH_SIZE = 10  # Number of concurrent requests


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


def read_csv_users(csv_file: str) -> List[Dict]:
    """Read users from CSV file."""
    users = []
    try:
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Parse roles (handle comma-separated values, remove duplicates)
                roles_str = row.get('roles', '').strip()
                roles = [r.strip() for r in roles_str.split(',') if r.strip()] if roles_str else []
                # Remove duplicates while preserving order
                roles = list(dict.fromkeys(roles))
                # Convert roles to uppercase and ROLE_ format
                roles = [role.upper() for role in roles]  # Convert to uppercase first
                roles = [f"ROLE_{role}" if not role.startswith("ROLE_") else role for role in roles]
                
                users.append({
                    'email': row.get('email_address', '').strip(),
                    'firstName': row.get('first_name', '').strip(),
                    'lastName': row.get('last_name', '').strip(),
                    'roles': roles
                })
        return users
    except FileNotFoundError:
        print(f"Error: CSV file '{csv_file}' not found.")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading CSV file: {e}")
        sys.exit(1)


def create_user(keycloak_url: str, realm: str, token: str, user_data: Dict) -> Tuple[bool, Optional[str], Optional[str], Optional[str]]:
    """
    Create a single user in Keycloak.
    Returns: (success, username, user_id, error_message)
    """
    users_url = f"{keycloak_url}/admin/realms/{realm}/users"
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    # Prepare user payload
    email = user_data['email']
    username = email.split('@')[0] if '@' in email else email  # Use email prefix as username
    
    payload = {
        "username": username,
        "email": email,
        "firstName": user_data['firstName'],
        "lastName": user_data['lastName'],
        "enabled": True,
        "emailVerified": True,
        "credentials": [{
            "type": "password",
            "value": DEFAULT_PASSWORD,
            "temporary": False
        }]
    }
    
    try:
        response = requests.post(users_url, headers=headers, json=payload, timeout=10)
        
        if response.status_code == 201:
            # Get user ID from Location header
            location = response.headers.get('Location', '')
            user_id = location.split('/')[-1] if location else None
            return (True, username, user_id, None)
        elif response.status_code == 409:
            # User already exists, try to get user ID
            user_id = get_user_id(keycloak_url, realm, token, username, email)
            return (False, username, user_id, "User already exists")
        else:
            return (False, username, None, f"HTTP {response.status_code}: {response.text}")
    except Exception as e:
        return (False, username, None, str(e))


def get_user_id(keycloak_url: str, realm: str, token: str, username: str, email: str) -> Optional[str]:
    """Get user ID by username or email."""
    users_url = f"{keycloak_url}/admin/realms/{realm}/users"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    # Try by username first
    params = {"username": username, "exact": "true"}
    try:
        response = requests.get(users_url, headers=headers, params=params, timeout=10)
        if response.status_code == 200:
            users = response.json()
            if users:
                return users[0].get('id')
    except:
        pass
    
    # Try by email
    params = {"email": email, "exact": "true"}
    try:
        response = requests.get(users_url, headers=headers, params=params, timeout=10)
        if response.status_code == 200:
            users = response.json()
            if users:
                return users[0].get('id')
    except:
        pass
    
    return None


def get_realm_roles(keycloak_url: str, realm: str, token: str) -> Dict[str, str]:
    """Get all realm roles and return a mapping of role name to role ID."""
    roles_url = f"{keycloak_url}/admin/realms/{realm}/roles"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.get(roles_url, headers=headers, timeout=10)
        if response.status_code == 200:
            roles = response.json()
            return {role['name']: role['id'] for role in roles}
        else:
            print(f"Warning: Failed to fetch realm roles (HTTP {response.status_code})")
            return {}
    except Exception as e:
        print(f"Warning: Error fetching realm roles: {e}")
        return {}


def assign_realm_roles(keycloak_url: str, realm: str, token: str, user_id: str, role_names: List[str]) -> Tuple[bool, str]:
    """
    Assign realm roles to a user.
    Returns: (success, error_message)
    """
    if not role_names:
        return (True, None)
    
    # Get all realm roles
    roles_map = get_realm_roles(keycloak_url, realm, token)
    
    # Find roles that exist
    roles_to_assign = []
    missing_roles = []
    
    for role_name in role_names:
        if role_name in roles_map:
            roles_to_assign.append({
                "id": roles_map[role_name],
                "name": role_name
            })
        else:
            missing_roles.append(role_name)
    
    if not roles_to_assign:
        if missing_roles:
            return (False, f"Roles not found: {', '.join(missing_roles)}")
        return (True, None)
    
    # Assign roles
    user_roles_url = f"{keycloak_url}/admin/realms/{realm}/users/{user_id}/role-mappings/realm"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(user_roles_url, headers=headers, json=roles_to_assign, timeout=10)
        if response.status_code == 204:
            warning = ""
            if missing_roles:
                warning = f" (Warning: Roles not found: {', '.join(missing_roles)})"
            return (True, warning)
        else:
            return (False, f"HTTP {response.status_code}: {response.text}")
    except Exception as e:
        return (False, str(e))


def process_user(keycloak_url: str, realm: str, token: str, user_data: Dict) -> Tuple[bool, str, str]:
    """
    Process a single user: create user and assign roles.
    Returns: (success, username, error_message)
    """
    # Create user
    success, username, user_id, error = create_user(keycloak_url, realm, token, user_data)
    
    if not success and not user_id:
        return (False, username, error)
    
    # If user was created or already exists, assign roles
    if user_id:
        role_success, role_error = assign_realm_roles(keycloak_url, realm, token, user_id, user_data['roles'])
        if not role_success:
            return (False, username, f"User {'created' if success else 'exists'} but role assignment failed: {role_error}")
        if role_error:
            return (True, username, role_error)
    
    return (True, username, None)


def main():
    """Main function to create users from CSV."""
    print(f"Connecting to Keycloak at {KEYCLOAK_URL}...")
    print(f"Authenticating in realm: {ADMIN_REALM}")
    print(f"Creating users in realm: {TARGET_REALM}")
    print(f"Reading users from: {CSV_FILE}")
    print("-" * 60)
    
    # Read users from CSV
    users = read_csv_users(CSV_FILE)
    print(f"✓ Found {len(users)} users in CSV file")
    
    # Get admin token
    token = get_admin_token(KEYCLOAK_URL, ADMIN_REALM, ADMIN_USERNAME, ADMIN_PASSWORD, ADMIN_CLIENT_ID, ADMIN_CLIENT_SECRET)
    if not token:
        print(f"\nFailed to get admin token.")
        print(f"Note: Admin authentication must use the '{ADMIN_REALM}' realm.")
        return
    
    print("✓ Admin token obtained")
    print(f"Starting user creation with {BATCH_SIZE} concurrent requests...")
    print("-" * 60)
    
    # Process users
    success_count = 0
    error_count = 0
    warnings = []
    start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=BATCH_SIZE) as executor:
        # Submit all tasks
        futures = {
            executor.submit(process_user, KEYCLOAK_URL, TARGET_REALM, token, user_data): user_data
            for user_data in users
        }
        
        # Process completed tasks
        for future in as_completed(futures):
            success, username, error = future.result()
            if success:
                success_count += 1
                if error:  # Warning message
                    warnings.append(f"{username}: {error}")
                if success_count % 10 == 0:
                    print(f"✓ Processed {success_count}/{len(users)} users...")
            else:
                error_count += 1
                print(f"✗ Failed to process {username}: {error}")
    
    elapsed_time = time.time() - start_time
    
    print("-" * 60)
    print(f"✓ Successfully processed: {success_count} users")
    print(f"✗ Failed: {error_count} users")
    if warnings:
        print(f"\n⚠ Warnings:")
        for warning in warnings[:10]:  # Show first 10 warnings
            print(f"  - {warning}")
        if len(warnings) > 10:
            print(f"  ... and {len(warnings) - 10} more warnings")
    print(f"⏱  Total time: {elapsed_time:.2f} seconds")
    if success_count > 0:
        print(f"📊 Average: {success_count / elapsed_time:.2f} users/second")
    print("-" * 60)
    print(f"\nDefault password for all users: {DEFAULT_PASSWORD}")
    print(f"Access Keycloak at: {KEYCLOAK_URL}")
    print(f"\nNote: Make sure the roles exist in the '{TARGET_REALM}' realm before running this script.")
    print(f"      If roles don't exist, they will be skipped with a warning.")


if __name__ == "__main__":
    main()
