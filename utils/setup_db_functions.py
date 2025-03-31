import os
import sys
from dotenv import load_dotenv

# Add the parent directory to sys.path to allow importing from the parent directory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.utils import get_clients, get_env_var

def setup_db_functions():
    """Set up database functions needed for Archon."""
    # Load environment variables
    load_dotenv()
    
    # Check if Supabase is configured
    supabase_url = get_env_var("SUPABASE_URL")
    supabase_key = get_env_var("SUPABASE_SERVICE_KEY")
    
    if not supabase_url or not supabase_key:
        print("⚠️ Supabase is not configured. Please set up your environment variables first.")
        return False
    
    # Initialize clients
    _, supabase = get_clients()
    
    try:
        # Read the SQL function definition
        sql_file_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 
                                     'create_get_distinct_sources.sql')
        
        with open(sql_file_path, 'r') as f:
            sql_function = f.read()
        
        # Execute the SQL function
        result = supabase.query(sql_function).execute()
        
        if hasattr(result, 'error') and result.error:
            print(f"Error setting up database functions: {result.error}")
            return False
        
        print("✅ Database functions set up successfully.")
        return True
    
    except Exception as e:
        print(f"Error setting up database functions: {str(e)}")
        return False

if __name__ == "__main__":
    # If run as a script, set up database functions
    setup_db_functions() 