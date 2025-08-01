import psycopg2

def fix_sequences():
    """Fix PostgreSQL sequences after manual data insertion"""
    
    postgres_config = {
        'host': 'localhost',
        'port': 5431,
        'database': 'postgres',
        'user': 'postgres',
        'password': 'seekaHostcms123'
    }
    
    # Connect to PostgreSQL
    print("Connecting to PostgreSQL...")
    postgres_conn = psycopg2.connect(**postgres_config)
    postgres_cursor = postgres_conn.cursor()
    
    try:
        # List of tables that need sequence fixes
        tables_to_fix = [
            'posts',
            'components_posts_post_primary_details',
            'components_posts_post_meta_data',
            'components_author_author_names',
            'posts_cmps',
            'files',  # Added files table
            'files_related_mph'  # Added files relationship table
        ]
        
        for table_name in tables_to_fix:
            print(f"Fixing sequence for table: {table_name}")
            
            # Get the current maximum ID from the table
            postgres_cursor.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table_name}")
            max_id = postgres_cursor.fetchone()[0]
            
            # Get the sequence name (PostgreSQL naming convention)
            sequence_name = f"{table_name}_id_seq"
            
            # Check if sequence exists
            postgres_cursor.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM pg_sequences 
                    WHERE schemaname = 'public' AND sequencename = %s
                )
            """, (sequence_name,))
            
            sequence_exists = postgres_cursor.fetchone()[0]
            
            if sequence_exists:
                # Set the sequence to the next value after the maximum ID
                next_val = max_id + 1
                postgres_cursor.execute(f"ALTER SEQUENCE {sequence_name} RESTART WITH {next_val}")
                print(f"  ✓ Set {sequence_name} to restart with {next_val}")
            else:
                print(f"  ⚠ Sequence {sequence_name} not found - this might be normal for some tables")
        
        # Commit the changes
        postgres_conn.commit()
        print("\n✅ All sequences have been fixed!")
        print("You should now be able to create new posts and files in Strapi without ID conflicts.")
        
    except Exception as e:
        print(f"❌ Error fixing sequences: {e}")
        postgres_conn.rollback()
        raise
    
    finally:
        postgres_cursor.close()
        postgres_conn.close()
        print("Database connection closed")

def check_sequences_status():
    """Check the current status of sequences vs actual data"""
    
    postgres_config = {
        'host': 'localhost',
        'port': 5431,
        'database': 'postgres',
        'user': 'postgres',
        'password': 'seekaHostcms123'
    }
    
    postgres_conn = psycopg2.connect(**postgres_config)
    postgres_cursor = postgres_conn.cursor()
    
    try:
        tables_to_check = [
            'posts',
            'components_posts_post_primary_details',
            'components_posts_post_meta_data',
            'components_author_author_names',
            'posts_cmps',
            'files',  # Added files table
            'files_related_mph'  # Added files relationship table
        ]
        
        print("Current sequence status:")
        print("-" * 60)
        
        for table_name in tables_to_check:
            # Get max ID from table
            postgres_cursor.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table_name}")
            max_id = postgres_cursor.fetchone()[0]
            
            # Get sequence current value
            sequence_name = f"{table_name}_id_seq"
            try:
                postgres_cursor.execute(f"SELECT last_value FROM {sequence_name}")
                seq_value = postgres_cursor.fetchone()[0]
                status = "✅ OK" if seq_value > max_id else "❌ CONFLICT"
                print(f"{table_name:40} | Max ID: {max_id:6} | Seq: {seq_value:6} | {status}")
            except:
                print(f"{table_name:40} | Max ID: {max_id:6} | Seq: N/A    | ⚠ No sequence")
        
    except Exception as e:
        print(f"Error checking sequences: {e}")
    
    finally:
        postgres_cursor.close()
        postgres_conn.close()

if __name__ == "__main__":
    print("PostgreSQL Sequence Fix Tool (with Files Table)")
    print("=" * 50)
    
    # First, check current status
    print("\n1. Checking current sequence status...")
    check_sequences_status()
    
    # Ask user if user want to proceed
    print("\n2. Do you want to fix the sequences? (y/n): ", end="")
    response = input().lower().strip()
    
    if response in ['y', 'yes']:
        print("\n3. Fixing sequences...")
        fix_sequences()
        
        print("\n4. Checking status after fix...")
        check_sequences_status()
    else:
        print("Sequence fix cancelled.")