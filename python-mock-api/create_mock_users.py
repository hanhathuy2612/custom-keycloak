#!/usr/bin/env python3
"""
Script to create mock users in Keycloak using the Admin REST API.
Creates NUM_USERS users with random data in the Formos realm.
"""

import requests
import json
import random
import string
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Optional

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

# First names and last names for generating realistic usernames
FIRST_NAMES = [
    "James", "Mary", "John", "Patricia", "Robert", "Jennifer", "Michael", "Linda",
    "William", "Elizabeth", "David", "Barbara", "Richard", "Susan", "Joseph", "Jessica",
    "Thomas", "Sarah", "Charles", "Karen", "Christopher", "Nancy", "Daniel", "Lisa",
    "Matthew", "Betty", "Anthony", "Margaret", "Mark", "Sandra", "Donald", "Ashley",
    "Steven", "Kimberly", "Paul", "Emily", "Andrew", "Donna", "Joshua", "Michelle",
    "Kenneth", "Carol", "Kevin", "Amanda", "Brian", "Dorothy", "George", "Melissa",
    "Timothy", "Deborah", "Ronald", "Stephanie", "Jason", "Rebecca", "Edward", "Sharon",
    "Jeffrey", "Laura", "Ryan", "Cynthia", "Jacob", "Kathleen", "Gary", "Amy",
    "Nicholas", "Angela", "Eric", "Shirley", "Jonathan", "Anna", "Stephen", "Brenda",
    "Larry", "Pamela", "Justin", "Emma", "Scott", "Nicole", "Brandon", "Helen",
    "Benjamin", "Samantha", "Samuel", "Katherine", "Frank", "Christine", "Gregory", "Debra",
    "Raymond", "Rachel", "Alexander", "Carolyn", "Patrick", "Janet", "Jack", "Catherine",
    "Dennis", "Maria", "Jerry", "Heather", "Tyler", "Diane", "Aaron", "Olivia",
    "Jose", "Julie", "Henry", "Joyce", "Adam", "Virginia", "Douglas", "Victoria",
    "Nathan", "Kelly", "Zachary", "Christina", "Kyle", "Joan", "Noah", "Evelyn",
    "Ethan", "Judith", "Jeremy", "Megan", "Christian", "Cheryl", "Keith", "Andrea",
    "Roger", "Hannah", "Terry", "Jacqueline", "Gerald", "Martha", "Harold", "Gloria",
    "Sean", "Teresa", "Austin", "Sara", "Carl", "Janice", "Arthur", "Marie",
    "Lawrence", "Julia", "Dylan", "Grace", "Jesse", "Judy", "Jordan", "Theresa",
    "Bryan", "Madison", "Billy", "Beverly", "Joe", "Denise", "Bruce", "Marilyn",
    "Gabriel", "Amber", "Logan", "Danielle", "Albert", "Rose", "Willie", "Brittany",
    "Alan", "Diana", "Juan", "Abigail", "Wayne", "Jane", "Roy", "Lori",
    "Ralph", "Mildred", "Randy", "Kathy", "Eugene", "Emma", "Vincent", "Catherine",
    "Russell", "Joan", "Louis", "Ashley", "Philip", "Judith", "Bobby", "Rose",
    "Johnny", "Janice", "Howard", "Kelly", "Ethan", "Nicole", "Arthur", "Judy"
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
    "Rodriguez", "Martinez", "Hernandez", "Lopez", "Wilson", "Anderson", "Thomas", "Taylor",
    "Moore", "Jackson", "Martin", "Lee", "Thompson", "White", "Harris", "Sanchez",
    "Clark", "Ramirez", "Lewis", "Robinson", "Walker", "Young", "Allen", "King",
    "Wright", "Scott", "Torres", "Nguyen", "Hill", "Flores", "Green", "Adams",
    "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell", "Carter", "Roberts",
    "Gomez", "Phillips", "Evans", "Turner", "Diaz", "Parker", "Cruz", "Edwards",
    "Collins", "Reyes", "Stewart", "Morris", "Morales", "Murphy", "Cook", "Rogers",
    "Gutierrez", "Ortiz", "Morgan", "Cooper", "Peterson", "Bailey", "Reed", "Kelly",
    "Howard", "Ramos", "Kim", "Cox", "Ward", "Richardson", "Watson", "Brooks",
    "Chavez", "Wood", "James", "Bennett", "Gray", "Mendoza", "Ruiz", "Hughes",
    "Price", "Alvarez", "Castillo", "Sanders", "Patel", "Myers", "Long", "Ross",
    "Foster", "Jimenez", "Powell", "Jenkins", "Perry", "Russell", "Sullivan", "Bell",
    "Coleman", "Butler", "Henderson", "Barnes", "Gonzales", "Fisher", "Vasquez", "Simmons",
    "Romero", "Jordan", "Patterson", "Alexander", "Hamilton", "Graham", "Reynolds", "Griffin",
    "Wallace", "Moreno", "West", "Cole", "Hayes", "Bryant", "Herrera", "Gibson",
    "Ellis", "Tran", "Medina", "Aguilar", "Stevens", "Murray", "Ford", "Castro",
    "Marshall", "Owens", "Harrison", "Fernandez", "Mcdonald", "Woods", "Washington", "Kennedy",
    "Wells", "Vargas", "Henry", "Chen", "Freeman", "Webb", "Tucker", "Guzman",
    "Burns", "Crawford", "Olson", "Simpson", "Porter", "Hunter", "Gordon", "Mendez",
    "Silva", "Shaw", "Snyder", "Mason", "Dixon", "Munoz", "Hunt", "Hicks",
    "Holmes", "Palmer", "Wagner", "Black", "Robertson", "Boyd", "Rose", "Stone",
    "Salazar", "Fox", "Warren", "Mills", "Meyer", "Rice", "Schmidt", "Garza",
    "Daniels", "Ferguson", "Nichols", "Stephens", "Soto", "Weaver", "Ryan", "Gardner",
    "Payne", "Grant", "Dunn", "Kelley", "Spencer", "Hawkins", "Arnold", "Pierce",
    "Vazquez", "Hansen", "Peters", "Santos", "Hart", "Bradley", "Knight", "Elliott",
    "Cunningham", "Duncan", "Armstrong", "Hudson", "Carroll", "Lane", "Riley", "Andrews",
    "Alvarado", "Ray", "Delgado", "Berry", "Perkins", "Hoffman", "Johnston", "Matthews",
    "Pena", "Richards", "Contreras", "Willis", "Carpenter", "Lawrence", "Sandoval", "Guerrero",
    "George", "Chapman", "Rios", "Estrada", "Ortega", "Watts", "Strickland", "Swanson",
    "Schwartz", "Norman", "Pope", "Hammond", "Flowers", "Cobb", "Moody", "Quinn",
    "Blake", "Maxwell", "Pope", "Lindsey", "Thornton", "Bautista", "Mullen", "Hurst",
    "Walsh", "Cannon", "Murphy", "Bauer", "Rivers", "Lyons", "Higgins", "Brock",
    "Sanford", "Bond", "Mcbride", "Holloway", "Summers", "Nash", "Lowe", "Lynch",
    "Briggs", "Vaughan", "Roth", "May", "Mccall", "Hendricks", "Mccormick", "Shepard",
    "Hebert", "Caldwell", "Stafford", "Gallegos", "Valdez", "Kirby", "Ayers", "Branch",
    "Velasquez", "Mcdaniel", "Preston", "Mccarthy", "Curtis", "Buchanan", "Dudley", "Fuller",
    "Valenzuela", "Barrera", "Mccarthy", "Cain", "Montgomery", "Gilbert", "Horton", "Briggs",
    "Sharp", "Bowman", "Moran", "Snyder", "Briggs", "Mccarthy", "Buchanan", "Cain"
]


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
    """Generate mock user data."""
    first_name = random.choice(FIRST_NAMES)
    last_name = random.choice(LAST_NAMES)
    username = f"user{index:04d}"  # user0001, user0002, etc.
    email = f"{username}@example.com"
    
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
            "employeeId": [f"EMP{index:06d}"],
            "department": [random.choice(["Engineering", "Sales", "Marketing", "HR", "Finance", "Operations"])]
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
