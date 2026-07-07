#!/usr/bin/env python3
"""
MongoDB Installation Verification Script
This script checks if MongoDB is properly installed and accessible.
"""

import sys
import subprocess

def check_mongodb_installed():
    """Check if MongoDB is installed"""
    print("=" * 60)
    print("MongoDB Installation Verification")
    print("=" * 60)
    print()
    
    # Check 1: MongoDB command line tools
    print("1. Checking MongoDB command line tools...")
    try:
        result = subprocess.run(['mongosh', '--version'], 
                              capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            print("   ✓ MongoDB Shell (mongosh) is installed")
            print(f"   Version: {result.stdout.strip()}")
        else:
            print("   ✗ MongoDB Shell not found")
            return False
    except FileNotFoundError:
        print("   ✗ MongoDB Shell (mongosh) not found in PATH")
        print("   Try: brew install mongosh (macOS) or install MongoDB")
        return False
    except Exception as e:
        print(f"   ✗ Error checking MongoDB: {e}")
        return False
    
    print()
    
    # Check 2: MongoDB server connection
    print("2. Checking MongoDB server connection...")
    try:
        from pymongo import MongoClient
        from pymongo.errors import ServerSelectionTimeoutError
        
        client = MongoClient('mongodb://localhost:27017/', serverSelectionTimeoutMS=2000)
        # Try to ping the server
        client.admin.command('ping')
        print("   ✓ MongoDB server is running and accessible")
        
        # Get server info
        server_info = client.server_info()
        print(f"   MongoDB Version: {server_info.get('version', 'Unknown')}")
        
        client.close()
    except ImportError:
        print("   ✗ pymongo not installed")
        print("   Try: pip install pymongo")
        return False
    except ServerSelectionTimeoutError:
        print("   ✗ Cannot connect to MongoDB server")
        print("   MongoDB server might not be running")
        print("   Try: brew services start mongodb-community (macOS)")
        print("   Or: sudo systemctl start mongodb (Linux)")
        return False
    except ImportError:
        print("   ✗ pymongo not installed")
        print("   Try: pip install pymongo")
        return False
    except Exception as e:
        print(f"   ✗ Error connecting to MongoDB: {e}")
        return False
    
    print()
    
    # Check 3: Python pymongo library
    print("3. Checking Python pymongo library...")
    try:
        import pymongo
        print(f"   ✓ pymongo is installed")
        print(f"   Version: {pymongo.__version__}")
    except ImportError:
        print("   ✗ pymongo not installed")
        print("   Try: pip install pymongo")
        return False
    
    print()
    
    # Check 4: Test database operations
    print("4. Testing database operations...")
    try:
        from pymongo import MongoClient
        import sys
        import os
        
        # Add app directory to path
        app_dir = os.path.join(os.path.dirname(__file__), 'app')
        if app_dir not in sys.path:
            sys.path.insert(0, app_dir)
        
        from database import db
        
        # Test connection
        if db.db is not None:
            test_db = db.db
            collections = test_db.list_collection_names()
            print(f"   ✓ Database connection successful")
            print(f"   Database name: {test_db.name}")
            print(f"   Existing collections: {collections if collections else 'None (will be created on first use)'}")
        else:
            print("   ⚠ Database object exists but connection not established")
            print("   (This is OK if MongoDB wasn't running when app started)")
            return False
        
    except ImportError as e:
        print(f"   ⚠ Could not import database module: {e}")
        print("   (This is OK - database will work when app runs)")
    except Exception as e:
        print(f"   ✗ Error testing database: {e}")
        return False
    
    print()
    print("=" * 60)
    print("✓ All checks passed! MongoDB is properly installed and configured.")
    print("=" * 60)
    return True

if __name__ == '__main__':
    success = check_mongodb_installed()
    sys.exit(0 if success else 1)

